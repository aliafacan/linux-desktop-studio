"""System capability detection with short TTL caching."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from pathlib import Path
import time
from typing import Any

from studio.core.commands import run_command, which_binary

_CACHE_TTL_SECONDS = 60.0
_cached_caps: SystemCapabilities | None = None
_cached_at: float = 0.0


@dataclass(frozen=True)
class SystemCapabilities:
    """Detected host capabilities relevant to Zorin Desktop Studio modules."""

    distro_id: str
    distro_name: str
    distro_version: str
    gnome_shell_version: str | None
    desktop_environment: str
    session_type: str
    systemd_available: bool
    dbus_available: bool
    gsettings_available: bool
    gnome_extensions_cli: bool
    flatpak_available: bool
    apt_available: bool
    dpkg_available: bool
    snap_available: bool
    polkit_available: bool
    nvidia_available: bool
    sourcedock_available: bool
    smartctl_available: bool = False
    nvme_cli_available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    info: dict[str, str] = {}
    if not path.is_file():
        return info
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            info[key.strip()] = val.strip().strip('"').strip("'")
    except OSError:
        pass
    return info


def _detect_gnome_shell_version() -> str | None:
    if which_binary("gnome-shell") is None:
        return None
    res = run_command(["gnome-shell", "--version"], timeout=5.0)
    if not res.ok:
        return None
    # Typical output: "GNOME Shell 43.9"
    parts = res.stdout.strip().split()
    for part in reversed(parts):
        if part and part[0].isdigit():
            return part
    return res.stdout.strip() or None


def _detect_sourcedock() -> bool:
    for name in ("sourcedock", "zorin-sourcedock"):
        if which_binary(name) is not None:
            return True
    return Path("/usr/bin/sourcedock").is_file()


def clear_capabilities_cache() -> None:
    """Reset the cached capability snapshot (primarily for tests)."""
    global _cached_caps, _cached_at
    _cached_caps = None
    _cached_at = 0.0


def detect_capabilities(*, force_refresh: bool = False) -> SystemCapabilities:
    """Detect and cache system capabilities for 60 seconds."""
    global _cached_caps, _cached_at
    now = time.monotonic()
    if not force_refresh and _cached_caps is not None and (now - _cached_at) < _CACHE_TTL_SECONDS:
        return _cached_caps

    os_rel = _read_os_release()
    caps = SystemCapabilities(
        distro_id=os_rel.get("ID", "unknown"),
        distro_name=os_rel.get("PRETTY_NAME") or os_rel.get("NAME", "Linux"),
        distro_version=os_rel.get("VERSION_ID", ""),
        gnome_shell_version=_detect_gnome_shell_version(),
        desktop_environment=os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        session_type=os.environ.get("XDG_SESSION_TYPE", "unknown"),
        systemd_available=Path("/run/systemd/system").is_dir() and which_binary("systemctl") is not None,
        dbus_available=bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) or which_binary("busctl") is not None,
        gsettings_available=which_binary("gsettings") is not None,
        gnome_extensions_cli=which_binary("gnome-extensions") is not None,
        flatpak_available=which_binary("flatpak") is not None,
        apt_available=which_binary("apt-get") is not None or which_binary("apt") is not None,
        dpkg_available=which_binary("dpkg-query") is not None or which_binary("dpkg") is not None,
        snap_available=which_binary("snap") is not None,
        polkit_available=which_binary("pkexec") is not None,
        nvidia_available=which_binary("nvidia-smi") is not None or Path("/proc/driver/nvidia").exists(),
        sourcedock_available=_detect_sourcedock(),
        smartctl_available=which_binary("smartctl") is not None,
        nvme_cli_available=which_binary("nvme") is not None,
    )
    _cached_caps = caps
    _cached_at = now
    return caps
