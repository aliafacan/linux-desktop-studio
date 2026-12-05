"""GNOME Shell Hibernate Status Button extension manager (GPL-2.0 external extension)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zipfile

HIBERNATE_EXT_UUID = "hibernate-status@dromi"
HIBERNATE_EXT_NAME = "Hibernate Status Button"
HIBERNATE_EXT_LICENSE = "GPL-2.0"
HIBERNATE_EXT_REPO = "https://github.com/arelange/gnome-shell-extension-hibernate-status"
LOCK_POWER_EXT_UUID = "lock-power@aliafacan.dev"
LOCK_POWER_EXT_SOURCE = Path(__file__).resolve().parents[2] / "vendor" / "managed_extensions" / LOCK_POWER_EXT_UUID
EGO_INFO_URL = "https://extensions.gnome.org/extension-info/"
EGO_BASE_URL = "https://extensions.gnome.org"


@dataclass(frozen=True)
class ExtensionStatus:
    uuid: str
    installed: bool
    enabled: bool
    state: str  # "enabled" | "disabled" | "error" | "not_installed"
    installed_version: str
    gnome_shell_version: str
    compatible: bool
    install_path: str
    is_system: bool
    error: str = ""


def user_extensions_dir() -> Path:
    return Path.home() / ".local" / "share" / "gnome-shell" / "extensions"


def system_extensions_dir() -> Path:
    return Path("/usr/share/gnome-shell/extensions")


def detect_gnome_shell_version() -> str:
    if not shutil.which("gnome-shell"):
        return ""
    try:
        res = subprocess.run(
            ["gnome-shell", "--version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0:
            parts = res.stdout.strip().split()
            if len(parts) >= 3:
                return parts[2]
    except Exception:
        pass
    return ""


def _major_version(ver: str) -> str:
    return ver.strip().split(".", 1)[0] if ver else ""


def get_extension_status(
    *,
    user_dir: Path | None = None,
    system_dir: Path | None = None,
    gnome_version: str | None = None,
) -> ExtensionStatus:
    u_dir = (user_dir or user_extensions_dir()) / HIBERNATE_EXT_UUID
    s_dir = (system_dir or system_extensions_dir()) / HIBERNATE_EXT_UUID
    g_ver = gnome_version if gnome_version is not None else detect_gnome_shell_version()
    g_major = _major_version(g_ver)

    target = u_dir if u_dir.is_dir() else (s_dir if s_dir.is_dir() else None)
    if target is None:
        return ExtensionStatus(
            uuid=HIBERNATE_EXT_UUID,
            installed=False,
            enabled=False,
            state="not_installed",
            installed_version="",
            gnome_shell_version=g_ver,
            compatible=True,
            install_path="",
            is_system=False,
        )

    is_sys = target == s_dir and not u_dir.is_dir()
    ext_ver = ""
    compatible = True
    meta_file = target / "metadata.json"
    if meta_file.is_file():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            ext_ver = str(meta.get("version", ""))
            supported = [str(v) for v in meta.get("shell-version", [])]
            if g_major and supported:
                compatible = any(_major_version(s) == g_major for s in supported)
        except Exception:
            pass

    enabled = False
    state = "disabled"
    err = ""
    if shutil.which("gnome-extensions"):
        try:
            res = subprocess.run(
                ["gnome-extensions", "info", HIBERNATE_EXT_UUID],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    low = line.strip().lower()
                    if low.startswith("state:") or low.startswith("durum:"):
                        val = low.split(":", 1)[1].strip()
                        if "enabled" in val or "active" in val:
                            enabled = True
                            state = "enabled"
                        elif "error" in val:
                            state = "error"
                        else:
                            state = "disabled"
        except Exception as exc:
            err = str(exc)

    return ExtensionStatus(
        uuid=HIBERNATE_EXT_UUID,
        installed=True,
        enabled=enabled,
        state=state,
        installed_version=ext_ver,
        gnome_shell_version=g_ver,
        compatible=compatible,
        install_path=str(target),
        is_system=is_sys,
        error=err,
    )


def fetch_extension_download_info(shell_version: str) -> tuple[str, str]:
    """Query extensions.gnome.org for a compatible (download_url, version) pair."""
    major = _major_version(shell_version)
    if not major:
        raise RuntimeError("GNOME Shell version could not be detected.")
    qs = urlencode({"uuid": HIBERNATE_EXT_UUID, "shell_version": major})
    url = f"{EGO_INFO_URL}?{qs}"
    req = Request(url, headers={"User-Agent": "ZorinDesktopStudio/3.0"})
    with urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dl_path = str(data.get("download_url", ""))
    if not dl_path.startswith("/"):
        raise RuntimeError("No compatible extension package returned by extensions.gnome.org.")
    return f"{EGO_BASE_URL}{dl_path}", str(data.get("version", ""))


from studio.extensions.manager import (
    MAX_EXTENSION_COMPRESSION_RATIO,
    MAX_EXTENSION_EXTRACTED_BYTES,
    MAX_EXTENSION_MEMBERS,
    MAX_EXTENSION_ZIP_BYTES,
    install_extension_archive,
    install_extension_by_uuid,
)


def install_extension_from_zip(
    zip_path: Path,
    target_dir: Path | None = None,
    *,
    expected_shell_version: str | None = None,
) -> Path:
    """Delegate validated extension archive extraction to the shared GNOME extensions service."""
    return install_extension_archive(
        zip_path,
        HIBERNATE_EXT_UUID,
        target_dir=target_dir,
        expected_shell_version=expected_shell_version,
    )


def install_extension(shell_version: str | None = None, target_dir: Path | None = None) -> tuple[bool, str]:
    """Delegate hibernate-status@dromi installation to the shared GNOME extensions service."""
    return install_extension_by_uuid(
        HIBERNATE_EXT_UUID,
        shell_version=shell_version,
        target_dir=target_dir,
    )


def enable_extension() -> tuple[bool, str]:
    if not shutil.which("gnome-extensions"):
        return False, "gnome-extensions command not found"
    res = subprocess.run(
        ["gnome-extensions", "enable", HIBERNATE_EXT_UUID],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if res.returncode == 0:
        return True, "enabled"
    return False, (res.stderr or res.stdout or "failed").strip()


def disable_extension() -> tuple[bool, str]:
    if not shutil.which("gnome-extensions"):
        return False, "gnome-extensions command not found"
    res = subprocess.run(
        ["gnome-extensions", "disable", HIBERNATE_EXT_UUID],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if res.returncode == 0:
        return True, "disabled"
    return False, (res.stderr or res.stdout or "failed").strip()


def uninstall_extension(user_dir: Path | None = None) -> tuple[bool, str]:
    disable_extension()
    dest = (user_dir or user_extensions_dir()) / HIBERNATE_EXT_UUID
    if shutil.which("gnome-extensions") and user_dir is None:
        res = subprocess.run(
            ["gnome-extensions", "uninstall", HIBERNATE_EXT_UUID],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0:
            return True, "uninstalled"
    if dest.is_dir():
        shutil.rmtree(dest)
        return True, "removed"
    return False, "Extension is not installed in user directory."


def lock_power_config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "zorin-desktop-studio" / "lock-power.json"


def read_lock_power_config() -> dict[str, object]:
    path = lock_power_config_path()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("schema_version", 1) != 1:
            return {}
        if not isinstance(value.get("enabled", False), bool):
            return {}
        result: dict[str, object] = {"schema_version": 1, "enabled": value.get("enabled", False)}
        for key in ("hibernate", "reboot", "poweroff"):
            if isinstance(value.get(key, False), bool):
                result[key] = value.get(key, False)
        labels = value.get("labels")
        if isinstance(labels, dict):
            result["labels"] = {key: str(labels[key])[:80] for key in ("hibernate", "reboot", "poweroff") if isinstance(labels.get(key), str)}
        return result
    except (OSError, ValueError):
        return {}


def write_lock_power_config(config: dict[str, object]) -> None:
    from studio.core.atomic_io import atomic_write_json
    clean: dict[str, object] = {"schema_version": 1, "enabled": config.get("enabled") is True}
    for key in ("hibernate", "reboot", "poweroff"):
        clean[key] = config.get(key) is True
    labels = config.get("labels")
    if isinstance(labels, dict):
        clean["labels"] = {key: str(labels[key])[:80] for key in ("hibernate", "reboot", "poweroff") if isinstance(labels.get(key), str)}
    atomic_write_json(lock_power_config_path(), clean, mode=0o600)


def query_lock_power_capabilities() -> dict[str, str]:
    """Read logind capabilities without changing policy or starting an action."""
    capabilities = {"hibernate": "unavailable", "reboot": "unavailable", "poweroff": "unavailable"}
    if not shutil.which("gdbus"):
        return capabilities
    methods = {"hibernate": "CanHibernate", "reboot": "CanReboot", "poweroff": "CanPowerOff"}
    for key, method in methods.items():
        result = subprocess.run(
            ["gdbus", "call", "--system", "--dest", "org.freedesktop.login1", "--object-path", "/org/freedesktop/login1", "--method", f"org.freedesktop.login1.Manager.{method}"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if result.returncode == 0:
            raw = result.stdout.lower()
            capabilities[key] = next((value for value in ("yes", "challenge", "no", "na") if value in raw), "unavailable")
    return capabilities


def get_lock_power_status(*, user_dir: Path | None = None, system_dir: Path | None = None) -> ExtensionStatus:
    """Report only the separately managed user extension.

    A same-UUID system extension is reported as a conflict; it is never copied
    over or modified by this manager.
    """
    u_dir = (user_dir or user_extensions_dir()) / LOCK_POWER_EXT_UUID
    s_dir = (system_dir or system_extensions_dir()) / LOCK_POWER_EXT_UUID
    g_ver = detect_gnome_shell_version()
    if s_dir.is_dir():
        return ExtensionStatus(LOCK_POWER_EXT_UUID, False, False, "conflict", "", g_ver, False, str(s_dir), True, "A system extension uses this UUID; the managed extension will not shadow it.")
    if not u_dir.is_dir():
        return ExtensionStatus(LOCK_POWER_EXT_UUID, False, False, "not_installed", "", g_ver, bool(g_ver), "", False, "")
    meta = u_dir / "metadata.json"
    installed_version = ""
    compatible = False
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        installed_version = str(data.get("version", ""))
        compatible = bool(g_ver) and any(str(v).split(".", 1)[0] == g_ver.split(".", 1)[0] for v in data.get("shell-version", []))
        if data.get("uuid") != LOCK_POWER_EXT_UUID:
            compatible = False
    except (OSError, ValueError, TypeError):
        return ExtensionStatus(LOCK_POWER_EXT_UUID, True, False, "error", "", g_ver, False, str(u_dir), False, "Invalid managed extension metadata.")
    enabled = False
    if shutil.which("gnome-extensions"):
        result = subprocess.run(["gnome-extensions", "info", LOCK_POWER_EXT_UUID], capture_output=True, text=True, timeout=5, check=False)
        enabled = result.returncode == 0 and any("enabled" in line.lower() for line in result.stdout.splitlines() if "state" in line.lower())
    state = "enabled" if enabled and compatible else "disabled" if compatible else "out_of_date"
    return ExtensionStatus(LOCK_POWER_EXT_UUID, True, enabled and compatible, state, installed_version, g_ver, compatible, str(u_dir), False)


def install_lock_power_extension(*, source_dir: Path | None = None, target_dir: Path | None = None) -> tuple[bool, str]:
    """Atomically install the bundled extension without touching system UUIDs."""
    source = (source_dir or LOCK_POWER_EXT_SOURCE).resolve()
    target_root = (target_dir or user_extensions_dir()).resolve()
    system_target = system_extensions_dir() / LOCK_POWER_EXT_UUID
    if system_target.is_dir():
        return False, "A system extension already owns lock-power@aliafacan.dev; it was not modified."
    metadata = source / "metadata.json"
    if not source.is_dir() or not metadata.is_file():
        return False, "Managed lock-power extension source is missing."
    try:
        parsed = json.loads(metadata.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "Managed lock-power metadata is invalid."
    if parsed.get("uuid") != LOCK_POWER_EXT_UUID:
        return False, "Managed lock-power metadata UUID mismatch."
    target_root.mkdir(parents=True, exist_ok=True)
    target = target_root / LOCK_POWER_EXT_UUID
    if target.is_dir() and not target.is_symlink():
        try:
            installed = json.loads((target / "metadata.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            installed = None
        if installed == parsed and (target / "extension.js").is_file():
            return True, "Managed lock-power extension is already up to date."
    staging = target_root / f".{LOCK_POWER_EXT_UUID}.staging"
    backup = target_root / f".{LOCK_POWER_EXT_UUID}.bak"
    lock = _ExtensionInstallLock(target_root, LOCK_POWER_EXT_UUID)
    if not lock.acquire():
        return False, "Concurrent lock-power installation is already in progress."
    try:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(source, staging)
        shutil.rmtree(backup, ignore_errors=True)
        if target.is_symlink():
            return False, "Refusing to replace a symbolic-link extension directory."
        if target.exists():
            target.rename(backup)
        staging.rename(target)
        shutil.rmtree(backup, ignore_errors=True)
    except OSError as exc:
        if not target.exists() and backup.exists():
            backup.rename(target)
        shutil.rmtree(staging, ignore_errors=True)
        return False, f"Lock-power installation failed: {exc}"
    finally:
        lock.release()
    return True, f"Installed {LOCK_POWER_EXT_UUID}"


def uninstall_lock_power_extension(*, user_dir: Path | None = None) -> tuple[bool, str]:
    status = get_lock_power_status(user_dir=user_dir)
    if not status.installed or status.is_system:
        return False, "Managed lock-power extension is not installed."
    disabled, message = disable_extension_by_uuid(LOCK_POWER_EXT_UUID)
    if not disabled:
        return False, f"Could not disable lock-power extension: {message}"
    target = (user_dir or user_extensions_dir()) / LOCK_POWER_EXT_UUID
    try:
        shutil.rmtree(target)
    except OSError as exc:
        return False, f"Lock-power removal failed: {exc}"
    return True, "Managed lock-power extension removed."


def enable_extension_by_uuid(uuid: str) -> tuple[bool, str]:
    if not shutil.which("gnome-extensions"):
        return False, "gnome-extensions command not found"
    if uuid != LOCK_POWER_EXT_UUID:
        return False, "Refusing to manage an unknown extension UUID."
    result = subprocess.run(["gnome-extensions", "enable", uuid], capture_output=True, text=True, timeout=5, check=False)
    return (True, "enabled") if result.returncode == 0 else (False, (result.stderr or result.stdout or "failed").strip())


def disable_extension_by_uuid(uuid: str) -> tuple[bool, str]:
    if not shutil.which("gnome-extensions"):
        return False, "gnome-extensions command not found"
    if uuid != LOCK_POWER_EXT_UUID:
        return False, "Refusing to manage an unknown extension UUID."
    result = subprocess.run(["gnome-extensions", "disable", uuid], capture_output=True, text=True, timeout=5, check=False)
    return (True, "disabled") if result.returncode == 0 else (False, (result.stderr or result.stdout or "failed").strip())
