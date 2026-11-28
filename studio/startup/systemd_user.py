"""Independent systemd user/system unit provider (MIT, safe systemctl calls)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess

CRITICAL_GNOME_PREFIXES = (
    "gnome-session",
    "gnome-shell",
    "dbus",
    "pipewire",
    "wireplumber",
    "xdg-desktop-portal",
    "at-spi",
    "gvfs",
)


@dataclass(frozen=True)
class SystemdUnitInfo:
    name: str
    unit_type: str  # "service" | "timer" | "socket"
    scope: str  # "user" | "system"
    description: str
    unit_file_state: str
    load_state: str
    active_state: str
    sub_state: str
    main_pid: int = 0
    result: str = ""
    active_enter: str = ""
    memory_bytes: int | None = None
    cpu_ns: int | None = None
    fragment_path: str = ""
    source_path: str = ""
    last_trigger: str = ""
    next_trigger: str = ""
    is_critical_gnome: bool = False
    is_read_only: bool = False
    autostart_desktop_source: str = ""


def is_critical_gnome_unit(name: str) -> bool:
    lowered = name.lower()
    return any(lowered.startswith(prefix) for prefix in CRITICAL_GNOME_PREFIXES)


def can_mutate_unit(unit: SystemdUnitInfo) -> tuple[bool, str]:
    """Determine whether start/stop/restart/enable/disable is allowed."""
    if unit.scope != "user":
        return False, "system_scope_readonly"
    if unit.unit_type == "socket":
        return False, "socket_readonly"
    if unit.is_critical_gnome:
        return False, "critical_gnome_unit"
    if unit.unit_file_state in {"masked", "static", "generated", "transient", "indirect"}:
        return False, f"state_{unit.unit_file_state}"
    return True, ""


def _run_systemctl(args: list[str], *, scope: str = "user", timeout: int = 10) -> subprocess.CompletedProcess[str]:
    if not shutil.which("systemctl"):
        return subprocess.CompletedProcess(["systemctl", *args], 127, stdout="", stderr="systemctl not found")
    flag = "--user" if scope == "user" else "--system"
    return subprocess.run(
        ["systemctl", flag, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def parse_unit_files_output(stdout: str) -> dict[str, str]:
    states: dict[str, str] = {}
    for line in stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            states[parts[0]] = parts[1]
    return states


def parse_show_output(stdout: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()
    return props


def _parse_int_or_none(value: str) -> int | None:
    if not value or value in {"[not set]", "infinity", "18446744073709551615"}:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def list_systemd_units(*, scope: str = "user", include_details: bool = True) -> list[SystemdUnitInfo]:
    """List service, timer, and socket units without modifying any system state."""
    res_units = _run_systemctl(
        ["list-units", "--type=service,timer,socket", "--all", "--no-pager", "--plain", "--output=json"],
        scope=scope,
    )
    raw_units: list[dict[str, str]] = []
    if res_units.returncode == 0 and res_units.stdout.strip().startswith("["):
        try:
            parsed = json.loads(res_units.stdout)
            if isinstance(parsed, list):
                raw_units = parsed
        except ValueError:
            raw_units = []
    else:
        fallback = _run_systemctl(
            ["list-units", "--type=service,timer,socket", "--all", "--no-pager", "--plain", "--no-legend"],
            scope=scope,
        )
        if fallback.returncode == 0:
            for line in fallback.stdout.splitlines():
                cols = line.split(None, 4)
                if len(cols) >= 4:
                    raw_units.append(
                        {
                            "unit": cols[0],
                            "load": cols[1],
                            "active": cols[2],
                            "sub": cols[3],
                            "description": cols[4] if len(cols) > 4 else "",
                        }
                    )

    uf_res = _run_systemctl(
        ["list-unit-files", "--type=service,timer,socket", "--no-pager", "--plain", "--no-legend"],
        scope=scope,
    )
    file_states = parse_unit_files_output(uf_res.stdout) if uf_res.returncode == 0 else {}

    units: list[SystemdUnitInfo] = []
    seen_names: set[str] = set()
    for item in raw_units:
        name = str(item.get("unit", "")).strip()
        if not name or "." not in name:
            continue
        seen_names.add(name)
        unit_type = name.rsplit(".", 1)[1]
        if unit_type not in {"service", "timer", "socket"}:
            continue
        uf_state = file_states.get(name, "unknown")
        critical = is_critical_gnome_unit(name)

        props: dict[str, str] = {}
        if include_details:
            show_res = _run_systemctl(
                [
                    "show",
                    name,
                    "-p",
                    "MainPID,Result,ActiveEnterTimestamp,MemoryCurrent,CPUUsageNSec,FragmentPath,SourcePath,LastTriggerUSec,NextElapseUSecRealtime",
                ],
                scope=scope,
                timeout=5,
            )
            if show_res.returncode == 0:
                props = parse_show_output(show_res.stdout)

        src_path = props.get("SourcePath", "")
        autostart_src = Path(src_path).name if src_path.endswith(".desktop") else ""
        info = SystemdUnitInfo(
            name=name,
            unit_type=unit_type,
            scope=scope,
            description=str(item.get("description", "")),
            unit_file_state=uf_state,
            load_state=str(item.get("load", "unknown")),
            active_state=str(item.get("active", "unknown")),
            sub_state=str(item.get("sub", "unknown")),
            main_pid=_parse_int_or_none(props.get("MainPID", "0")) or 0,
            result=props.get("Result", ""),
            active_enter=props.get("ActiveEnterTimestamp", ""),
            memory_bytes=_parse_int_or_none(props.get("MemoryCurrent", "")),
            cpu_ns=_parse_int_or_none(props.get("CPUUsageNSec", "")),
            fragment_path=props.get("FragmentPath", ""),
            source_path=src_path,
            last_trigger=props.get("LastTriggerUSec", ""),
            next_trigger=props.get("NextElapseUSecRealtime", ""),
            is_critical_gnome=critical,
            is_read_only=False,
            autostart_desktop_source=autostart_src,
        )
        mutable, _reason = can_mutate_unit(info)
        if not mutable:
            info = SystemdUnitInfo(**{**info.__dict__, "is_read_only": True})
        units.append(info)

    # Also include disabled unit files that are not currently loaded
    for name, uf_state in file_states.items():
        if name in seen_names or "." not in name:
            continue
        unit_type = name.rsplit(".", 1)[1]
        if unit_type not in {"service", "timer", "socket"}:
            continue
        critical = is_critical_gnome_unit(name)
        info = SystemdUnitInfo(
            name=name,
            unit_type=unit_type,
            scope=scope,
            description="",
            unit_file_state=uf_state,
            load_state="unloaded",
            active_state="inactive",
            sub_state="dead",
            is_critical_gnome=critical,
            is_read_only=(scope != "user" or unit_type == "socket" or critical or uf_state in {"masked", "static", "generated"}),
        )
        units.append(info)

    return sorted(units, key=lambda u: (u.scope != "user", u.active_state != "failed", u.name.casefold()))


def run_user_unit_action(unit: SystemdUnitInfo, action: str) -> None:
    """Execute an explicit single action (start/stop/restart/enable/disable) on an eligible user unit."""
    if action not in {"start", "stop", "restart", "enable", "disable"}:
        raise ValueError(f"Unsupported unit action: {action}")
    allowed, reason = can_mutate_unit(unit)
    if not allowed:
        raise PermissionError(f"Unit action blocked ({reason}): {unit.name}")
    res = _run_systemctl([action, unit.name], scope="user", timeout=15)
    if res.returncode != 0:
        msg = res.stderr.strip() or res.stdout.strip() or f"systemctl {action} failed"
        raise RuntimeError(msg)
