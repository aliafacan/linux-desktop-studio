"""GNOME Shell Hibernate Status Button extension manager (GPL-2.0 external extension)."""

from __future__ import annotations

from dataclasses import dataclass
import json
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


MAX_EXTENSION_ZIP_BYTES = 10 * 1024 * 1024
MAX_EXTENSION_EXTRACTED_BYTES = 25 * 1024 * 1024
MAX_EXTENSION_MEMBERS = 500
MAX_EXTENSION_COMPRESSION_RATIO = 50


def _shell_major_matches(meta_versions: object, expected_shell_version: str) -> bool:
    if not isinstance(meta_versions, list) or not meta_versions:
        return True
    expected_major = expected_shell_version.strip().split(".", 1)[0]
    if not expected_major:
        return True
    for raw in meta_versions:
        ver_str = str(raw).strip()
        if ver_str == expected_shell_version or ver_str.split(".", 1)[0] == expected_major:
            return True
    return False


def install_extension_from_zip(
    zip_path: Path,
    target_dir: Path | None = None,
    *,
    expected_shell_version: str | None = None,
) -> Path:
    """Safely extract a validated extension archive without path traversal, symlinks, or zip bombs."""
    if not zip_path.is_file():
        raise FileNotFoundError(f"Extension archive not found: {zip_path}")
    if zip_path.stat().st_size > MAX_EXTENSION_ZIP_BYTES:
        raise ValueError(f"Extension archive exceeds maximum size of {MAX_EXTENSION_ZIP_BYTES} bytes")

    dest = (target_dir or user_extensions_dir()) / HIBERNATE_EXT_UUID
    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_EXTENSION_MEMBERS:
            raise ValueError(f"Extension archive exceeds maximum member count ({MAX_EXTENSION_MEMBERS})")

        seen_names: set[str] = set()
        total_uncompressed = 0
        for info in infos:
            member = info.filename
            if member in seen_names:
                raise ValueError(f"Duplicate zip member path: {member}")
            seen_names.add(member)
            if member.startswith("/") or ".." in Path(member).parts:
                raise ValueError(f"Unsafe zip member path: {member}")
            # Reject symlinks (mode 0120000)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"Symlink entries are not allowed: {member}")
            total_uncompressed += max(0, info.file_size)
            if total_uncompressed > MAX_EXTENSION_EXTRACTED_BYTES:
                raise ValueError(
                    f"Extension archive extracted size exceeds {MAX_EXTENSION_EXTRACTED_BYTES} bytes"
                )
            if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_EXTENSION_COMPRESSION_RATIO:
                raise ValueError(f"Suspicious compression ratio for member: {member}")

        with tempfile.TemporaryDirectory() as stage_tmp:
            stage = Path(stage_tmp)
            zf.extractall(stage)
            meta_path = stage / "metadata.json"
            if not meta_path.is_file():
                raise ValueError("Extension archive missing metadata.json")
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError("Extension metadata.json is invalid JSON") from exc
            if not isinstance(meta, dict) or meta.get("uuid") != HIBERNATE_EXT_UUID:
                raise ValueError(f"Extension metadata.json UUID mismatch (expected {HIBERNATE_EXT_UUID})")
            if expected_shell_version and not _shell_major_matches(meta.get("shell-version"), expected_shell_version):
                raise ValueError(
                    f"Extension metadata.json shell-version incompatible with GNOME Shell {expected_shell_version}"
                )

            dest.parent.mkdir(parents=True, exist_ok=True)
            backup = dest.with_name(f"{HIBERNATE_EXT_UUID}.bak")
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
            if dest.exists():
                dest.rename(backup)
            try:
                shutil.copytree(stage, dest)
            except Exception:
                if backup.exists() and not dest.exists():
                    backup.rename(dest)
                raise
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
    return dest


def install_extension(shell_version: str | None = None, target_dir: Path | None = None) -> tuple[bool, str]:
    ver = shell_version or detect_gnome_shell_version()
    dl_url, ext_ver = fetch_extension_download_info(ver)
    if not dl_url.startswith("https://"):
        return False, "Refusing non-HTTPS extension download URL."
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        req = Request(dl_url, headers={"User-Agent": "ZorinDesktopStudio/3.0"})
        total = 0
        with urlopen(req, timeout=15) as resp, tmp_path.open("wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_EXTENSION_ZIP_BYTES:
                    raise ValueError(f"Extension download exceeds maximum size of {MAX_EXTENSION_ZIP_BYTES} bytes")
                out.write(chunk)
        dest = install_extension_from_zip(tmp_path, target_dir=target_dir, expected_shell_version=ver)
        return True, f"Installed v{ext_ver} to {dest}"
    finally:
        tmp_path.unlink(missing_ok=True)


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
