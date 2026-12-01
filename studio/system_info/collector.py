"""Read-only system and hardware collector using /proc, /sys, and safe command helpers."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import socket

from studio.core.capabilities import detect_capabilities
from studio.core.commands import run_command, which_binary
from studio.system_info.models import (
    BatteryInfo,
    CpuInfo,
    GeneralSystemInfo,
    GpuInfo,
    MemoryInfo,
    StorageMountInfo,
    SystemSnapshot,
)

_IGNORED_FSTYPES = frozenset(
    {
        "proc",
        "sysfs",
        "devtmpfs",
        "devpts",
        "tmpfs",
        "cgroup",
        "cgroup2",
        "pstore",
        "bpf",
        "tracefs",
        "debugfs",
        "securityfs",
        "configfs",
        "fusectl",
        "squashfs",
        "overlay",
        "autofs",
        "mqueue",
        "hugetlbfs",
    }
)


def _read_uptime_seconds() -> float:
    try:
        raw = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
        return float(raw)
    except Exception:
        return 0.0


def _detect_gtk_version() -> str | None:
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # pyright: ignore[reportMissingModuleSource]

        return f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}"
    except Exception:
        return None


def collect_general_info() -> GeneralSystemInfo:
    caps = detect_capabilities()
    return GeneralSystemInfo(
        distro=caps.distro_name,
        distro_version=caps.distro_version,
        kernel=platform.release(),
        arch=platform.machine(),
        hostname=socket.gethostname(),
        desktop_env=caps.desktop_environment,
        gnome_shell_version=caps.gnome_shell_version,
        session_type=caps.session_type,
        uptime_seconds=_read_uptime_seconds(),
        python_version=platform.python_version(),
        gtk_version=_detect_gtk_version(),
    )


def _read_cpu_temperature() -> float | None:
    thermal_root = Path("/sys/class/thermal")
    if not thermal_root.is_dir():
        return None
    for zone in sorted(thermal_root.glob("thermal_zone*")):
        try:
            ztype = (zone / "type").read_text(encoding="utf-8").strip().lower()
            if any(k in ztype for k in ("x86_pkg_temp", "coretemp", "k10temp", "cpu", "acpitz")):
                milli = int((zone / "temp").read_text(encoding="utf-8").strip())
                if 0 < milli < 150000:
                    return round(milli / 1000.0, 1)
        except Exception:
            continue
    return None


def collect_cpu_info(cpuinfo_path: Path = Path("/proc/cpuinfo")) -> CpuInfo:
    model = platform.processor() or "Unknown CPU"
    physical_ids: set[tuple[str, str]] = set()
    freqs: list[float] = []

    if cpuinfo_path.is_file():
        phys_id = ""
        core_id = ""
        for line in cpuinfo_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                if phys_id or core_id:
                    physical_ids.add((phys_id, core_id))
                phys_id = ""
                core_id = ""
                continue
            if ":" not in line:
                continue
            key, val = (p.strip() for p in line.split(":", 1))
            if key == "model name" and val:
                model = val
            elif key == "physical id":
                phys_id = val
            elif key == "core id":
                core_id = val
            elif key == "cpu MHz":
                try:
                    freqs.append(float(val))
                except ValueError:
                    pass
        if phys_id or core_id:
            physical_ids.add((phys_id, core_id))

    logical = os.cpu_count() or 1
    physical = len(physical_ids) if physical_ids else logical
    freq_mhz = round(sum(freqs) / len(freqs), 1) if freqs else None
    load_1m = None
    try:
        load_1m = round(os.getloadavg()[0], 2)
    except OSError:
        pass
    return CpuInfo(
        model=model,
        physical_cores=physical,
        logical_cores=logical,
        freq_mhz=freq_mhz,
        temperature_c=_read_cpu_temperature(),
        load_1m=load_1m,
    )


def parse_meminfo(meminfo_text: str) -> MemoryInfo:
    values_kb: dict[str, int] = {}
    for line in meminfo_text.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        parts = rest.strip().split()
        if parts and parts[0].isdigit():
            values_kb[key.strip()] = int(parts[0])

    total = values_kb.get("MemTotal", 0) * 1024
    avail = values_kb.get("MemAvailable", values_kb.get("MemFree", 0)) * 1024
    cached = values_kb.get("Cached", 0) * 1024
    used = max(0, total - avail)
    swap_total = values_kb.get("SwapTotal", 0) * 1024
    swap_free = values_kb.get("SwapFree", 0) * 1024
    swap_used = max(0, swap_total - swap_free)
    zrams = tuple(
        sorted(p.name for p in Path("/sys/block").glob("zram*") if p.is_dir())
    ) if Path("/sys/block").is_dir() else ()
    return MemoryInfo(
        total_bytes=total,
        available_bytes=avail,
        used_bytes=used,
        cached_bytes=cached,
        swap_total_bytes=swap_total,
        swap_used_bytes=swap_used,
        zram_devices=zrams,
    )


def collect_memory_info(meminfo_path: Path = Path("/proc/meminfo")) -> MemoryInfo:
    if not meminfo_path.is_file():
        return MemoryInfo(0, 0, 0, 0, 0, 0)
    return parse_meminfo(meminfo_path.read_text(encoding="utf-8", errors="replace"))


def collect_gpu_info() -> tuple[GpuInfo, ...]:
    gpus: list[GpuInfo] = []
    if which_binary("nvidia-smi") is not None:
        res = run_command(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,temperature.gpu,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=5.0,
        )
        if res.ok:
            for line in res.stdout.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 5:
                    gpus.append(
                        GpuInfo(
                            name=parts[0],
                            vendor="NVIDIA",
                            driver="nvidia",
                            driver_version=parts[1],
                            vram_mb=int(float(parts[2])) if parts[2].replace(".", "", 1).isdigit() else None,
                            temperature_c=float(parts[3]) if parts[3].replace(".", "", 1).isdigit() else None,
                            utilization_pct=float(parts[4]) if parts[4].replace(".", "", 1).isdigit() else None,
                            discrete=True,
                        )
                    )

    if not gpus and which_binary("lspci") is not None:
        res = run_command(["lspci", "-nn"], timeout=5.0)
        if res.ok:
            for line in res.stdout.splitlines():
                lower = line.lower()
                if "vga compatible controller" in lower or "3d controller" in lower:
                    desc = line.split(":", 2)[-1].strip() if ":" in line else line
                    vendor = "NVIDIA" if "nvidia" in lower else ("AMD" if "amd" in lower or "ati" in lower else ("Intel" if "intel" in lower else "Unknown"))
                    gpus.append(GpuInfo(name=desc, vendor=vendor, discrete=("3d controller" in lower or vendor == "NVIDIA")))
    return tuple(gpus)


def collect_storage_info(mounts_path: Path = Path("/proc/mounts")) -> tuple[StorageMountInfo, ...]:
    mounts: list[StorageMountInfo] = []
    seen_mounts: set[str] = set()
    if not mounts_path.is_file():
        return ()
    for line in mounts_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        dev, mnt, fstype = parts[0], parts[1], parts[2]
        if fstype in _IGNORED_FSTYPES or not dev.startswith("/dev/"):
            continue
        if mnt in seen_mounts:
            continue
        seen_mounts.add(mnt)
        try:
            usage = shutil.disk_usage(mnt)
        except OSError:
            continue
        mounts.append(
            StorageMountInfo(
                device=dev,
                mount_point=mnt,
                fstype=fstype,
                total_bytes=usage.total,
                used_bytes=usage.used,
                free_bytes=usage.free,
            )
        )
    return tuple(mounts)


def collect_battery_info(power_supply_dir: Path = Path("/sys/class/power_supply")) -> BatteryInfo:
    if not power_supply_dir.is_dir():
        return BatteryInfo(present=False)
    bat_dir: Path | None = None
    ac_online: bool | None = None
    for entry in sorted(power_supply_dir.iterdir()):
        try:
            ptype = (entry / "type").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if ptype == "Battery" and bat_dir is None:
            bat_dir = entry
        elif ptype == "Mains" and ac_online is None:
            try:
                ac_online = (entry / "online").read_text(encoding="utf-8").strip() == "1"
            except OSError:
                pass

    power_profile = None
    if which_binary("powerprofilesctl") is not None:
        res = run_command(["powerprofilesctl", "get"], timeout=3.0)
        if res.ok:
            power_profile = res.stdout.strip() or None

    if bat_dir is None:
        return BatteryInfo(present=False, ac_online=ac_online, power_profile=power_profile)

    def _read_float(name: str) -> float | None:
        p = bat_dir / name
        if not p.is_file():
            return None
        try:
            return float(p.read_text(encoding="utf-8").strip())
        except Exception:
            return None

    pct = _read_float("capacity")
    status = "Unknown"
    if (bat_dir / "status").is_file():
        status = (bat_dir / "status").read_text(encoding="utf-8").strip() or "Unknown"
    design_uwh = _read_float("energy_full_design")
    full_uwh = _read_float("energy_full")
    health = round((full_uwh / design_uwh) * 100.0, 1) if (design_uwh and full_uwh and design_uwh > 0) else None
    return BatteryInfo(
        present=True,
        percentage=pct,
        status=status,
        health_pct=health,
        energy_full_design_wh=round(design_uwh / 1_000_000.0, 2) if design_uwh else None,
        energy_full_wh=round(full_uwh / 1_000_000.0, 2) if full_uwh else None,
        ac_online=ac_online,
        power_profile=power_profile,
    )


def collect_system_snapshot() -> SystemSnapshot:
    """Collect a full read-only system & hardware snapshot."""
    return SystemSnapshot(
        general=collect_general_info(),
        cpu=collect_cpu_info(),
        memory=collect_memory_info(),
        gpus=collect_gpu_info(),
        storage=collect_storage_info(),
        battery=collect_battery_info(),
    )
