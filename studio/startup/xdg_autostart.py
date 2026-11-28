"""Independent XDG Autostart provider (MIT, zero GPL-3.0 code)."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from autostart import AUTOSTART_FILE, WATCHER_AUTOSTART_FILE
from studio.core.atomic_io import atomic_write_text

_FIELD_CODE_RE = re.compile(r"\s+%[fFuUdDnNickvm]")
STUDIO_MANAGED_FILENAMES = {AUTOSTART_FILE.name, WATCHER_AUTOSTART_FILE.name}


@dataclass(frozen=True)
class XdgAutostartEntry:
    filename: str
    name: str
    exec_cmd: str
    icon: str
    comment: str
    working_dir: str
    enabled: bool
    hidden: bool
    is_system: bool
    has_user_override: bool
    is_studio_managed: bool
    path: Path
    only_show_in: tuple[str, ...] = ()
    not_show_in: tuple[str, ...] = ()
    try_exec: str = ""
    terminal: bool = False
    autostart_delay: int = 0
    broken_symlink: bool = False
    exec_valid: bool = True
    working_dir_valid: bool = True
    desktop_compatible: bool = True
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class DuplicateAutostartGroup:
    reason: str
    confidence: str  # "high" | "medium"
    entries: tuple[XdgAutostartEntry, ...] = field(default_factory=tuple)


def user_autostart_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "autostart"


def system_autostart_dirs() -> list[Path]:
    raw = os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg")
    dirs: list[Path] = []
    for part in raw.split(":"):
        cleaned = part.strip()
        if cleaned:
            dirs.append(Path(cleaned) / "autostart")
    return dirs or [Path("/etc/xdg/autostart")]


def current_desktops() -> set[str]:
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "")
    return {item.strip().lower() for item in raw.split(":") if item.strip()}


def _parse_desktop_entry(path: Path) -> dict[str, str]:
    fields: dict[str, str] = {}
    in_entry = False
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("["):
            in_entry = stripped == "[Desktop Entry]"
            continue
        if in_entry and "=" in stripped:
            key, value = stripped.split("=", 1)
            fields[key.strip()] = value.strip()
    return fields


def strip_exec_field_codes(exec_cmd: str) -> str:
    return _FIELD_CODE_RE.sub("", (exec_cmd or "").strip()).strip()


def validate_exec_command(exec_cmd: str) -> bool:
    cleaned = strip_exec_field_codes(exec_cmd)
    if not cleaned:
        return False
    try:
        parts = shlex.split(cleaned)
    except ValueError:
        return False
    if not parts:
        return False
    binary = parts[0]
    if os.path.isabs(binary):
        return Path(binary).is_file() and os.access(binary, os.X_OK)
    return shutil.which(binary) is not None


def _check_desktop_compatibility(
    only_show_in: tuple[str, ...],
    not_show_in: tuple[str, ...],
    try_exec: str,
) -> bool:
    if try_exec:
        ok = Path(try_exec).is_file() if os.path.isabs(try_exec) else shutil.which(try_exec) is not None
        if not ok:
            return False
    desktops = current_desktops()
    if desktops:
        if only_show_in and not (desktops & {d.lower() for d in only_show_in}):
            return False
        if not_show_in and (desktops & {d.lower() for d in not_show_in}):
            return False
    return True


def list_xdg_autostart_entries() -> list[XdgAutostartEntry]:
    """List user and system XDG autostart entries respecting priority and overrides."""
    resolved: dict[str, tuple[Path, bool, bool]] = {}

    for sys_dir in reversed(system_autostart_dirs()):
        if not sys_dir.is_dir():
            continue
        for item in sorted(sys_dir.glob("*.desktop")):
            resolved[item.name] = (item, True, False)

    usr_dir = user_autostart_dir()
    if usr_dir.is_dir():
        for item in sorted(usr_dir.iterdir()):
            if not item.name.endswith(".desktop"):
                continue
            was_sys = item.name in resolved
            resolved[item.name] = (item, was_sys, was_sys)

    entries: list[XdgAutostartEntry] = []
    for filename, (path, is_system, has_override) in resolved.items():
        broken_symlink = path.is_symlink() and not path.exists()
        is_studio = filename in STUDIO_MANAGED_FILENAMES
        if broken_symlink:
            entries.append(
                XdgAutostartEntry(
                    filename=filename,
                    name=filename.removesuffix(".desktop"),
                    exec_cmd="",
                    icon="dialog-warning-symbolic",
                    comment="",
                    working_dir="",
                    enabled=False,
                    hidden=False,
                    is_system=is_system,
                    has_user_override=has_override,
                    is_studio_managed=is_studio,
                    path=path,
                    broken_symlink=True,
                    exec_valid=False,
                    working_dir_valid=True,
                    desktop_compatible=False,
                    issues=("broken_symlink",),
                )
            )
            continue

        try:
            fields = _parse_desktop_entry(path)
        except OSError:
            continue

        name = fields.get("Name") or filename.removesuffix(".desktop")
        exec_cmd = fields.get("Exec", "")
        icon = fields.get("Icon", "application-x-executable")
        comment = fields.get("Comment", "")
        working_dir = fields.get("Path", "")
        hidden = fields.get("Hidden", "false").lower() == "true"
        gnome_enabled = fields.get("X-GNOME-Autostart-enabled", "true").lower() != "false"
        enabled = (not hidden) and gnome_enabled
        only_show = tuple(x.strip() for x in fields.get("OnlyShowIn", "").split(";") if x.strip())
        not_show = tuple(x.strip() for x in fields.get("NotShowIn", "").split(";") if x.strip())
        try_exec = fields.get("TryExec", "")
        terminal = fields.get("Terminal", "false").lower() == "true"
        try:
            delay = max(0, int(fields.get("X-GNOME-Autostart-Delay", "0")))
        except ValueError:
            delay = 0

        exec_valid = validate_exec_command(exec_cmd)
        working_dir_valid = True if not working_dir else Path(working_dir).expanduser().is_dir()
        compatible = _check_desktop_compatibility(only_show, not_show, try_exec)

        issues: list[str] = []
        if not exec_valid:
            issues.append("missing_executable")
        if not working_dir_valid:
            issues.append("invalid_working_dir")
        if not compatible:
            issues.append("incompatible_condition")

        entries.append(
            XdgAutostartEntry(
                filename=filename,
                name=name,
                exec_cmd=exec_cmd,
                icon=icon,
                comment=comment,
                working_dir=working_dir,
                enabled=enabled,
                hidden=hidden,
                is_system=is_system,
                has_user_override=has_override,
                is_studio_managed=is_studio,
                path=path,
                only_show_in=only_show,
                not_show_in=not_show,
                try_exec=try_exec,
                terminal=terminal,
                autostart_delay=delay,
                broken_symlink=False,
                exec_valid=exec_valid,
                working_dir_valid=working_dir_valid,
                desktop_compatible=compatible,
                issues=tuple(issues),
            )
        )

    return sorted(entries, key=lambda e: (not e.is_studio_managed, e.is_system, e.name.casefold()))


def detect_duplicate_autostart_entries(entries: list[XdgAutostartEntry]) -> list[DuplicateAutostartGroup]:
    """Identify probable duplicate XDG autostart entries with confidence levels."""
    by_exec: dict[str, list[XdgAutostartEntry]] = {}
    by_name: dict[str, list[XdgAutostartEntry]] = {}
    for entry in entries:
        if entry.broken_symlink or not entry.enabled:
            continue
        norm_exec = strip_exec_field_codes(entry.exec_cmd).casefold()
        if norm_exec:
            by_exec.setdefault(norm_exec, []).append(entry)
        norm_name = entry.name.strip().casefold()
        if norm_name:
            by_name.setdefault(norm_name, []).append(entry)

    groups: list[DuplicateAutostartGroup] = []
    seen_pairs: set[frozenset[str]] = set()
    for _cmd, items in by_exec.items():
        if len(items) > 1:
            key = frozenset(i.filename for i in items)
            seen_pairs.add(key)
            groups.append(DuplicateAutostartGroup(reason="identical_exec", confidence="high", entries=tuple(items)))

    for _nm, items in by_name.items():
        if len(items) > 1:
            key = frozenset(i.filename for i in items)
            if key not in seen_pairs:
                groups.append(DuplicateAutostartGroup(reason="same_name", confidence="medium", entries=tuple(items)))

    return groups


def set_xdg_autostart_enabled(entry: XdgAutostartEntry, enabled: bool) -> Path:
    """Enable or disable an XDG autostart entry at user level without touching system files."""
    if entry.broken_symlink:
        raise ValueError("Cannot toggle a broken symbolic link.")
    usr_dir = user_autostart_dir()
    usr_dir.mkdir(parents=True, exist_ok=True)
    target = usr_dir / entry.filename
    source = target if target.is_file() else entry.path

    lines = [
        ln
        for ln in source.read_text(encoding="utf-8", errors="replace").splitlines()
        if not ln.strip().startswith(("Hidden=", "X-GNOME-Autostart-enabled="))
    ]
    if enabled:
        lines.append("X-GNOME-Autostart-enabled=true")
    else:
        lines.append("Hidden=true")
        lines.append("X-GNOME-Autostart-enabled=false")

    atomic_write_text(target, "\n".join(lines) + "\n", mode=0o644)
    return target


def create_xdg_autostart_entry(
    name: str,
    exec_cmd: str,
    *,
    comment: str = "",
    icon: str = "application-x-executable",
    working_dir: str = "",
    terminal: bool = False,
    delay: int = 0,
) -> Path:
    """Create a new user XDG autostart .desktop file atomically."""
    clean_name = name.strip()
    clean_exec = exec_cmd.strip()
    if not clean_name or not clean_exec:
        raise ValueError("Name and Exec command are required.")

    usr_dir = user_autostart_dir()
    usr_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", clean_name.lower()).strip("-") or "custom"
    target = usr_dir / f"zds-{slug}.desktop"
    counter = 2
    while target.exists():
        target = usr_dir / f"zds-{slug}-{counter}.desktop"
        counter += 1

    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={clean_name}",
        f"Exec={clean_exec}",
        f"Icon={icon.strip() or 'application-x-executable'}",
    ]
    if comment.strip():
        lines.append(f"Comment={comment.strip()}")
    if working_dir.strip():
        lines.append(f"Path={working_dir.strip()}")
    if delay > 0:
        lines.append(f"X-GNOME-Autostart-Delay={int(delay)}")
    lines.append(f"Terminal={'true' if terminal else 'false'}")
    lines.append("X-GNOME-Autostart-enabled=true")
    atomic_write_text(target, "\n".join(lines) + "\n", mode=0o644)
    return target


def update_xdg_autostart_entry(
    entry: XdgAutostartEntry,
    *,
    name: str,
    exec_cmd: str,
    comment: str = "",
    working_dir: str = "",
    terminal: bool = False,
    delay: int = 0,
) -> Path:
    """Update an existing autostart entry into the user autostart directory."""
    if entry.is_studio_managed:
        raise ValueError("Studio-managed entries must be controlled via Studio settings.")
    clean_name = name.strip()
    clean_exec = exec_cmd.strip()
    if not clean_name or not clean_exec:
        raise ValueError("Name and Exec command are required.")

    usr_dir = user_autostart_dir()
    usr_dir.mkdir(parents=True, exist_ok=True)
    target = usr_dir / entry.filename
    source = target if target.is_file() else entry.path

    lines = [
        ln
        for ln in source.read_text(encoding="utf-8", errors="replace").splitlines()
        if not ln.strip().startswith(("Name=", "Exec=", "Comment=", "Path=", "Terminal=", "X-GNOME-Autostart-Delay="))
    ]
    lines.append(f"Name={clean_name}")
    lines.append(f"Exec={clean_exec}")
    if comment.strip():
        lines.append(f"Comment={comment.strip()}")
    if working_dir.strip():
        lines.append(f"Path={working_dir.strip()}")
    if delay > 0:
        lines.append(f"X-GNOME-Autostart-Delay={int(delay)}")
    lines.append(f"Terminal={'true' if terminal else 'false'}")
    atomic_write_text(target, "\n".join(lines) + "\n", mode=0o644)
    return target


def remove_user_xdg_autostart_entry(entry: XdgAutostartEntry) -> None:
    """Remove a user-owned autostart entry (or user override). Never touches system files."""
    if entry.is_studio_managed:
        raise ValueError("Studio-managed entries must be controlled via Studio settings.")
    usr_path = user_autostart_dir() / entry.filename
    if usr_path.is_file() or usr_path.is_symlink():
        usr_path.unlink(missing_ok=True)


def test_launch_autostart_entry(entry: XdgAutostartEntry) -> subprocess.Popen:
    """Launch an autostart command safely without shell=True after explicit user confirmation."""
    cleaned = strip_exec_field_codes(entry.exec_cmd)
    if not cleaned:
        raise ValueError("No executable command defined.")
    argv = shlex.split(cleaned)
    if not argv:
        raise ValueError("Empty command.")
    cwd = entry.working_dir if entry.working_dir and Path(entry.working_dir).is_dir() else None
    if entry.terminal:
        term = shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal")
        if term:
            argv = [term, "-e", *argv]
    return subprocess.Popen(
        argv,
        cwd=cwd,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
