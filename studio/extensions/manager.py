"""General GNOME Shell extension discovery, lifecycle, validation, and conflict rules."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zipfile

from studio.core.commands import run_command, which_binary
from studio.extensions.models import (
    ExtensionCatalogItem,
    ExtensionConflictWarning,
    ExtensionInfo,
)

EGO_BASE_URL = "https://extensions.gnome.org"
EGO_INFO_URL = f"{EGO_BASE_URL}/extension-info/"
EGO_QUERY_URL = f"{EGO_BASE_URL}/extension-query/"

MAX_EXTENSION_ZIP_BYTES = 10 * 1024 * 1024
MAX_EXTENSION_EXTRACTED_BYTES = 25 * 1024 * 1024
MAX_EXTENSION_MEMBERS = 500
MAX_EXTENSION_COMPRESSION_RATIO = 50

DEFAULT_SYSTEM_EXTENSION_DIRS: tuple[Path, ...] = (
    Path("/usr/share/gnome-shell/extensions"),
    Path("/usr/local/share/gnome-shell/extensions"),
)

# Advisory conflict groups (overlapping active extensions).
_CONFLICT_GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "dock_taskbar",
        "Multiple dock/taskbar extensions are active simultaneously.",
        (
            "dash-to-dock@micxgx.gmail.com",
            "ubuntu-dock@ubuntu.com",
            "zorin-taskbar@zorinos.com",
            "dash-to-panel@jderose9.github.com",
        ),
    ),
    (
        "keep_awake",
        "Multiple inhibit/keep-awake extensions are active simultaneously.",
        (
            "caffeine@patapon.info",
            "espresso@coadmunkee.github.com",
        ),
    ),
)


def user_extensions_dir() -> Path:
    return Path.home() / ".local" / "share" / "gnome-shell" / "extensions"


def detect_gnome_shell_version() -> str | None:
    if which_binary("gnome-shell") is None:
        return None
    res = run_command(["gnome-shell", "--version"], timeout=5.0)
    if not res.ok:
        return None
    for part in reversed(res.stdout.strip().split()):
        if part and part[0].isdigit():
            return part
    return None


def shell_major_matches(meta_versions: object, expected_shell_version: str | None) -> bool:
    if not expected_shell_version:
        return True
    if not isinstance(meta_versions, (list, tuple)) or not meta_versions:
        return True
    expected_major = expected_shell_version.strip().split(".", 1)[0]
    if not expected_major:
        return True
    for raw in meta_versions:
        ver_str = str(raw).strip()
        if ver_str == expected_shell_version or ver_str.split(".", 1)[0] == expected_major:
            return True
    return False


def _read_enabled_uuids_via_cli() -> set[str] | None:
    if which_binary("gnome-extensions") is None:
        return None
    res = run_command(["gnome-extensions", "list", "--enabled"], timeout=5.0)
    if not res.ok:
        return None
    return {line.strip() for line in res.stdout.splitlines() if line.strip()}


def _read_enabled_uuids_via_gsettings() -> set[str]:
    if which_binary("gsettings") is None:
        return set()
    res = run_command(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], timeout=5.0)
    if not res.ok:
        return set()
    raw = res.stdout.strip()
    if not raw.startswith("["):
        return set()
    try:
        parsed = json.loads(raw.replace("'", '"'))
        if isinstance(parsed, list):
            return {str(item) for item in parsed}
    except json.JSONDecodeError:
        pass
    return set()


def _scan_dir(
    root: Path,
    scope: str,
    enabled_uuids: set[str],
    shell_version: str | None,
) -> list[ExtensionInfo]:
    items: list[ExtensionInfo] = []
    if not root.is_dir():
        return items
    for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.endswith(".bak"):
            continue
        meta_path = entry / "metadata.json"
        if not meta_path.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            items.append(
                ExtensionInfo(
                    uuid=entry.name,
                    name=entry.name,
                    description="",
                    version="",
                    enabled=entry.name in enabled_uuids,
                    state="ERROR",
                    scope=scope,
                    path=str(entry),
                    has_prefs=(entry / "prefs.js").is_file(),
                    compatible=False,
                    error="Invalid metadata.json",
                )
            )
            continue

        uuid = str(meta.get("uuid") or entry.name)
        shell_vers = tuple(str(v) for v in (meta.get("shell-version") or []) if v is not None)
        compat = shell_major_matches(shell_vers, shell_version)
        enabled = uuid in enabled_uuids
        state = "ENABLED" if enabled else "DISABLED"
        if not compat:
            state = "OUT_OF_DATE" if not enabled else "ENABLED"

        items.append(
            ExtensionInfo(
                uuid=uuid,
                name=str(meta.get("name") or uuid),
                description=str(meta.get("description") or ""),
                version=str(meta.get("version") or meta.get("version-name") or ""),
                enabled=enabled,
                state=state,
                scope=scope,
                path=str(entry),
                has_prefs=(entry / "prefs.js").is_file(),
                url=str(meta.get("url") or ""),
                shell_versions=shell_vers,
                compatible=compat,
            )
        )
    return items


def list_installed_extensions(
    *,
    shell_version: str | None = None,
    user_dir: Path | None = None,
    system_dirs: tuple[Path, ...] | None = None,
) -> list[ExtensionInfo]:
    """Discover installed user and system GNOME Shell extensions."""
    ver = shell_version if shell_version is not None else detect_gnome_shell_version()
    enabled = _read_enabled_uuids_via_cli()
    if enabled is None:
        enabled = _read_enabled_uuids_via_gsettings()

    u_dir = user_dir or user_extensions_dir()
    s_dirs = system_dirs if system_dirs is not None else DEFAULT_SYSTEM_EXTENSION_DIRS

    seen: set[str] = set()
    result: list[ExtensionInfo] = []
    for ext in _scan_dir(u_dir, "user", enabled, ver):
        seen.add(ext.uuid)
        result.append(ext)
    for s_dir in s_dirs:
        for ext in _scan_dir(s_dir, "system", enabled, ver):
            if ext.uuid not in seen:
                seen.add(ext.uuid)
                result.append(ext)
    return result


def enable_extension(uuid: str) -> tuple[bool, str]:
    res = run_command(["gnome-extensions", "enable", uuid], timeout=5.0)
    if res.ok:
        return True, "enabled"
    return False, (res.stderr or res.stdout or "failed").strip()


def disable_extension(uuid: str) -> tuple[bool, str]:
    res = run_command(["gnome-extensions", "disable", uuid], timeout=5.0)
    if res.ok:
        return True, "disabled"
    return False, (res.stderr or res.stdout or "failed").strip()


def open_extension_prefs(uuid: str) -> tuple[bool, str]:
    res = run_command(["gnome-extensions", "prefs", uuid], timeout=5.0)
    if res.ok:
        return True, "opened"
    return False, (res.stderr or res.stdout or "failed").strip()


def uninstall_user_extension(uuid: str, user_dir: Path | None = None) -> tuple[bool, str]:
    """Remove a user-installed extension directory; refuses system extensions."""
    u_dir = (user_dir or user_extensions_dir()).resolve()
    target = (u_dir / uuid).resolve()
    if not target.is_relative_to(u_dir) or target == u_dir:
        return False, f"Invalid extension UUID path: {uuid}"
    if not target.exists():
        return False, f"User extension not found: {uuid} (system extensions are read-only)"
    shutil.rmtree(target)
    return True, f"Removed {uuid}"


def install_extension_archive(
    zip_path: Path,
    expected_uuid: str,
    *,
    target_dir: Path | None = None,
    expected_shell_version: str | None = None,
) -> Path:
    """Safely validate and extract a GNOME extension archive without traversal, symlinks, or zip bombs."""
    if not zip_path.is_file():
        raise FileNotFoundError(f"Extension archive not found: {zip_path}")
    if zip_path.stat().st_size > MAX_EXTENSION_ZIP_BYTES:
        raise ValueError(f"Extension archive exceeds maximum size of {MAX_EXTENSION_ZIP_BYTES} bytes")

    dest = (target_dir or user_extensions_dir()) / expected_uuid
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
            if not isinstance(meta, dict) or meta.get("uuid") != expected_uuid:
                raise ValueError(f"Extension metadata.json UUID mismatch (expected {expected_uuid})")
            if expected_shell_version and not shell_major_matches(
                meta.get("shell-version"), expected_shell_version
            ):
                raise ValueError(
                    f"Extension metadata.json shell-version incompatible with GNOME Shell {expected_shell_version}"
                )

            dest.parent.mkdir(parents=True, exist_ok=True)
            backup = dest.with_name(f"{expected_uuid}.bak")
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


def fetch_extension_download_info(uuid: str, shell_version: str | None = None) -> tuple[str, str]:
    ver = shell_version or detect_gnome_shell_version()
    params = {"uuid": uuid}
    if ver:
        params["shell_version"] = ver
    url = f"{EGO_INFO_URL}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "ZorinDesktopStudio/3.0"})
    with urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dl_path = str(data.get("download_url", ""))
    if not dl_path.startswith("/"):
        raise RuntimeError(f"No compatible extension package returned for {uuid}.")
    return f"{EGO_BASE_URL}{dl_path}", str(data.get("version", ""))


def install_extension_by_uuid(
    uuid: str,
    *,
    shell_version: str | None = None,
    target_dir: Path | None = None,
) -> tuple[bool, str]:
    ver = shell_version or detect_gnome_shell_version()
    dl_url, ext_ver = fetch_extension_download_info(uuid, shell_version=ver)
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
        dest = install_extension_archive(
            tmp_path, uuid, target_dir=target_dir, expected_shell_version=ver
        )
        return True, f"Installed v{ext_ver} to {dest}"
    finally:
        tmp_path.unlink(missing_ok=True)


def search_extensions(
    query: str,
    *,
    shell_version: str | None = None,
    sort: str = "popularity",
    page: int = 1,
) -> list[ExtensionCatalogItem]:
    """Query extensions.gnome.org catalog safely with short timeout."""
    params: dict[str, str | int] = {"search": query.strip(), "sort": sort, "page": max(1, page)}
    if shell_version:
        params["shell_version"] = shell_version
    url = f"{EGO_QUERY_URL}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "ZorinDesktopStudio/3.0"})
    with urlopen(req, timeout=10) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    results: list[ExtensionCatalogItem] = []
    for raw in payload.get("extensions", []) or []:
        if not isinstance(raw, dict):
            continue
        uuid = str(raw.get("uuid") or "")
        if not uuid:
            continue
        shell_map = raw.get("shell_version_map") or {}
        shell_vers = tuple(sorted(str(k) for k in shell_map.keys())) if isinstance(shell_map, dict) else ()
        link = str(raw.get("link") or "")
        full_url = f"{EGO_BASE_URL}{link}" if link.startswith("/") else link
        results.append(
            ExtensionCatalogItem(
                uuid=uuid,
                name=str(raw.get("name") or uuid),
                description=str(raw.get("description") or ""),
                creator=str(raw.get("creator") or ""),
                url=full_url,
                version=str(raw.get("version") or ""),
                shell_versions=shell_vers,
            )
        )
    return results


def detect_extension_conflicts(extensions: list[ExtensionInfo]) -> list[ExtensionConflictWarning]:
    """Return advisory conflict warnings when multiple active extensions overlap."""
    active_uuids = {ext.uuid for ext in extensions if ext.enabled}
    warnings: list[ExtensionConflictWarning] = []
    for category, message, group_uuids in _CONFLICT_GROUPS:
        present = tuple(u for u in group_uuids if u in active_uuids)
        if len(present) >= 2:
            warnings.append(
                ExtensionConflictWarning(
                    category=category,
                    uuids=present,
                    message=message,
                )
            )
    return warnings
