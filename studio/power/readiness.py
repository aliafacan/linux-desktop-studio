"""System readiness checks and D-Bus logind queries for Hibernate / Hybrid Sleep."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess


@dataclass(frozen=True)
class PowerCapabilities:
    can_hibernate: str
    can_hybrid_sleep: str
    can_suspend_then_hibernate: str
    error: str = ""


@dataclass(frozen=True)
class MemorySwapInfo:
    ram_bytes: int
    swap_total_bytes: int
    swap_free_bytes: int
    swap_devices: tuple[str, ...]
    zram_only: bool

    @property
    def ram_gib(self) -> float:
        return round(self.ram_bytes / (1024**3), 2)

    @property
    def swap_gib(self) -> float:
        return round(self.swap_total_bytes / (1024**3), 2)

    @property
    def sufficient_for_hibernate(self) -> bool:
        return (not self.zram_only) and self.swap_total_bytes >= self.ram_bytes > 0


@dataclass(frozen=True)
class SecureBootInfo:
    state: str  # "enabled" | "disabled" | "unsupported" | "unknown"
    detail: str = ""


@dataclass(frozen=True)
class KernelResumeInfo:
    has_resume_param: bool
    resume_target: str
    resume_offset: str
    sleep_states: tuple[str, ...]
    disk_modes: tuple[str, ...]
    cmdline: str


@dataclass(frozen=True)
class NvidiaPowerInfo:
    nvidia_present: bool
    services: dict[str, str]  # unit -> enabled/disabled/missing

    @property
    def all_enabled(self) -> bool:
        if not self.nvidia_present:
            return True
        return all(v == "enabled" for v in self.services.values())


@dataclass(frozen=True)
class PowerReadinessReport:
    capabilities: PowerCapabilities
    memory_swap: MemorySwapInfo
    secure_boot: SecureBootInfo
    kernel_resume: KernelResumeInfo
    nvidia: NvidiaPowerInfo


def _query_gdbus_can(method: str) -> tuple[str, str]:
    if not shutil.which("gdbus"):
        return "unavailable", "gdbus not found"
    try:
        res = subprocess.run(
            [
                "gdbus",
                "call",
                "--system",
                "--dest",
                "org.freedesktop.login1",
                "--object-path",
                "/org/freedesktop/login1",
                "--method",
                f"org.freedesktop.login1.Manager.{method}",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        if res.returncode != 0:
            return "unavailable", (res.stderr or res.stdout or "").strip()
        m = re.search(r"'([^']+)'", res.stdout)
        return (m.group(1) if m else res.stdout.strip()), ""
    except Exception as exc:
        return "unavailable", str(exc)


def query_logind_capabilities() -> PowerCapabilities:
    """Query CanHibernate, CanHybridSleep, CanSuspendThenHibernate via logind D-Bus."""
    hib, e1 = _query_gdbus_can("CanHibernate")
    hyb, e2 = _query_gdbus_can("CanHybridSleep")
    sth, e3 = _query_gdbus_can("CanSuspendThenHibernate")
    err = "; ".join(x for x in (e1, e2, e3) if x)
    return PowerCapabilities(
        can_hibernate=hib,
        can_hybrid_sleep=hyb,
        can_suspend_then_hibernate=sth,
        error=err,
    )


def read_memory_swap_info(
    meminfo_path: Path = Path("/proc/meminfo"),
    swaps_path: Path = Path("/proc/swaps"),
) -> MemorySwapInfo:
    ram_kb = 0
    swap_total_kb = 0
    swap_free_kb = 0
    try:
        for line in meminfo_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                ram_kb = int(line.split()[1])
            elif line.startswith("SwapTotal:"):
                swap_total_kb = int(line.split()[1])
            elif line.startswith("SwapFree:"):
                swap_free_kb = int(line.split()[1])
    except Exception:
        pass

    devices: list[str] = []
    try:
        lines = swaps_path.read_text(encoding="utf-8").splitlines()
        for line in lines[1:]:
            parts = line.split()
            if parts:
                devices.append(parts[0])
    except Exception:
        pass

    zram_only = bool(devices) and all("zram" in d for d in devices)
    return MemorySwapInfo(
        ram_bytes=ram_kb * 1024,
        swap_total_bytes=swap_total_kb * 1024,
        swap_free_bytes=swap_free_kb * 1024,
        swap_devices=tuple(devices),
        zram_only=zram_only,
    )


def read_secure_boot_info(efivars_dir: Path = Path("/sys/firmware/efi/efivars")) -> SecureBootInfo:
    if shutil.which("mokutil"):
        try:
            res = subprocess.run(
                ["mokutil", "--sb-state"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            out = (res.stdout or res.stderr or "").strip()
            low = out.lower()
            if "secureboot enabled" in low:
                return SecureBootInfo(state="enabled", detail=out)
            if "secureboot disabled" in low:
                return SecureBootInfo(state="disabled", detail=out)
            if "efi variables are not supported" in low:
                return SecureBootInfo(state="unsupported", detail=out)
        except Exception:
            pass

    if efivars_dir.is_dir():
        for p in efivars_dir.glob("SecureBoot-*"):
            try:
                data = p.read_bytes()
                if len(data) >= 5:
                    return SecureBootInfo(
                        state="enabled" if data[-1] == 1 else "disabled",
                        detail=p.name,
                    )
            except Exception:
                pass
    return SecureBootInfo(state="unknown", detail="")


def read_kernel_resume_info(
    cmdline_path: Path = Path("/proc/cmdline"),
    state_path: Path = Path("/sys/power/state"),
    disk_path: Path = Path("/sys/power/disk"),
) -> KernelResumeInfo:
    cmdline = ""
    try:
        cmdline = cmdline_path.read_text(encoding="utf-8").strip()
    except Exception:
        pass

    resume_target = ""
    resume_offset = ""
    for token in cmdline.split():
        if token.startswith("resume="):
            resume_target = token.split("=", 1)[1]
        elif token.startswith("resume_offset="):
            resume_offset = token.split("=", 1)[1]

    sleep_states: tuple[str, ...] = ()
    disk_modes: tuple[str, ...] = ()
    try:
        sleep_states = tuple(state_path.read_text(encoding="utf-8").split())
    except Exception:
        pass
    try:
        raw_disk = disk_path.read_text(encoding="utf-8").split()
        disk_modes = tuple(tok.strip("[]") for tok in raw_disk)
    except Exception:
        pass

    return KernelResumeInfo(
        has_resume_param=bool(resume_target),
        resume_target=resume_target,
        resume_offset=resume_offset,
        sleep_states=sleep_states,
        disk_modes=disk_modes,
        cmdline=cmdline,
    )


def read_nvidia_power_info(nvidia_version_path: Path = Path("/proc/driver/nvidia/version")) -> NvidiaPowerInfo:
    present = nvidia_version_path.is_file()
    if not present and shutil.which("lsmod"):
        try:
            res = subprocess.run(["lsmod"], capture_output=True, text=True, timeout=3, check=False)
            if "nvidia" in (res.stdout or ""):
                present = True
        except Exception:
            pass

    units = ("nvidia-hibernate.service", "nvidia-suspend.service", "nvidia-resume.service")
    services: dict[str, str] = {}
    if shutil.which("systemctl"):
        for u in units:
            try:
                res = subprocess.run(
                    ["systemctl", "is-enabled", u],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                out = (res.stdout or "").strip().lower()
                if res.returncode == 0 and out == "enabled":
                    services[u] = "enabled"
                elif out in {"disabled", "static", "masked", "indirect"}:
                    services[u] = out
                else:
                    services[u] = "missing"
            except Exception:
                services[u] = "unknown"
    else:
        for u in units:
            services[u] = "unknown"

    return NvidiaPowerInfo(nvidia_present=present, services=services)


def collect_power_readiness() -> PowerReadinessReport:
    """Collect all non-destructive power/hibernation readiness diagnostics."""
    return PowerReadinessReport(
        capabilities=query_logind_capabilities(),
        memory_swap=read_memory_swap_info(),
        secure_boot=read_secure_boot_info(),
        kernel_resume=read_kernel_resume_info(),
        nvidia=read_nvidia_power_info(),
    )


def trigger_power_action(action: str) -> tuple[bool, str]:
    """Execute hibernate / hybrid-sleep / suspend-then-hibernate via systemctl."""
    allowed = {"hibernate", "hybrid-sleep", "suspend-then-hibernate"}
    if action not in allowed:
        raise ValueError(f"Unsupported power action: {action}")
    if not shutil.which("systemctl"):
        return False, "systemctl command not found"
    res = subprocess.run(
        ["systemctl", action],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if res.returncode == 0:
        return True, (res.stdout or "ok").strip()
    return False, (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
