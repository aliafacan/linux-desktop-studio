"""Read-only /proc process metrics, interval CPU% measurement, and match confidence."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class ProcessSample:
    pid: int
    start_ticks: int
    cpu_ticks: int
    rss_kib: int | None
    exe_path: str
    cgroup_unit: str
    uptime_seconds: float | None


def read_total_cpu_ticks() -> int | None:
    try:
        first_line = Path("/proc/stat").read_text(encoding="utf-8", errors="replace").splitlines()[0]
        parts = first_line.split()
        if parts[0] != "cpu":
            return None
        return sum(int(x) for x in parts[1:])
    except (OSError, ValueError, IndexError):
        return None


def _system_uptime_seconds() -> float | None:
    try:
        raw = Path("/proc/uptime").read_text(encoding="utf-8", errors="replace").split()[0]
        return float(raw)
    except (OSError, ValueError, IndexError):
        return None


def _extract_cgroup_unit(pid: int) -> str:
    try:
        text = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    for line in text.splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3:
            cg_path = parts[2].strip()
            for segment in reversed(cg_path.split("/")):
                if segment.endswith((".service", ".scope", ".slice")) and segment != "init.scope":
                    return segment
    return ""


def read_proc_sample(pid: int) -> ProcessSample | None:
    """Safely read process stat, RSS, exe, and cgroup unit from /proc."""
    if pid <= 0:
        return None
    proc_dir = Path(f"/proc/{pid}")
    if not proc_dir.is_dir():
        return None
    try:
        stat_raw = (proc_dir / "stat").read_text(encoding="utf-8", errors="replace")
        rparen = stat_raw.rfind(")")
        if rparen == -1:
            return None
        fields = stat_raw[rparen + 2 :].split()
        # fields[0] is state (field 3 in proc(5)): utime=11, stime=12, starttime=19
        utime = int(fields[11])
        stime = int(fields[12])
        start_ticks = int(fields[19])
    except (OSError, ValueError, IndexError):
        return None

    rss_kib: int | None = None
    try:
        for line in (proc_dir / "status").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("VmRSS:"):
                rss_kib = int(line.split()[1])
                break
    except (OSError, ValueError, IndexError):
        rss_kib = None

    exe_path = ""
    try:
        exe_path = os.readlink(proc_dir / "exe")
    except OSError:
        exe_path = ""

    uptime_sec: float | None = None
    sys_up = _system_uptime_seconds()
    clk_tck = os.sysconf(os.sysconf_names["SC_CLK_TCK"]) if hasattr(os, "sysconf") else 100
    if sys_up is not None and clk_tck > 0:
        uptime_sec = max(0.0, sys_up - (start_ticks / float(clk_tck)))

    return ProcessSample(
        pid=pid,
        start_ticks=start_ticks,
        cpu_ticks=utime + stime,
        rss_kib=rss_kib,
        exe_path=exe_path,
        cgroup_unit=_extract_cgroup_unit(pid),
        uptime_seconds=uptime_sec,
    )


def measure_cpu_percent(
    pid: int,
    prev_sample: ProcessSample | None,
    prev_total_ticks: int | None,
) -> tuple[float | None, ProcessSample | None, int | None]:
    """Compute interval CPU% while guarding against PID reuse and missing data."""
    current = read_proc_sample(pid)
    total_now = read_total_cpu_ticks()
    if current is None or total_now is None:
        return None, None, total_now

    if (
        prev_sample is None
        or prev_total_ticks is None
        or prev_sample.pid != current.pid
        or prev_sample.start_ticks != current.start_ticks
    ):
        return None, current, total_now

    delta_total = total_now - prev_total_ticks
    delta_proc = current.cpu_ticks - prev_sample.cpu_ticks
    if delta_total <= 0 or delta_proc < 0:
        return None, current, total_now

    cpu_count = os.cpu_count() or 1
    pct = (delta_proc / float(delta_total)) * 100.0 * cpu_count
    return round(min(max(pct, 0.0), 100.0 * cpu_count), 1), current, total_now


def match_process_confidence(
    sample: ProcessSample | None,
    *,
    expected_unit: str = "",
    expected_main_pid: int | None = None,
    expected_exe: str = "",
) -> str:
    """Return 'exact', 'probable', or 'unknown' match confidence."""
    if sample is None:
        return "unknown"
    if expected_main_pid and sample.pid == expected_main_pid:
        return "exact"
    if expected_unit and sample.cgroup_unit and sample.cgroup_unit == expected_unit:
        return "exact"
    if expected_exe and sample.exe_path:
        if os.path.basename(expected_exe) == os.path.basename(sample.exe_path):
            return "probable"
    return "unknown"
