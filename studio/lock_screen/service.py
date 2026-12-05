"""Safe GNOME lock-screen theme configuration.

The service edits only a detected GNOME mode file containing
``themeResourceName``.  It never copies or modifies a system extension.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import fcntl
from pathlib import Path
import shlex
from typing import Any

from studio.core.atomic_io import atomic_write_json, atomic_write_text
from studio.core.capabilities import _read_os_release
from studio.core.commands import run_command, which_binary


@dataclass(frozen=True)
class LockScreenThemeState:
    schema_version: int
    mode: str
    target: str
    target_id: str
    original_resource: str
    applied_resource: str
    original_digest: str
    applied_digest: str
    backup_path: str = ""


@dataclass(frozen=True)
class LockScreenThemeStatus:
    supported: bool
    distro_id: str
    distro_name: str
    gnome_version: str
    mode_path: str
    current_resource: str
    original_resource: str
    themes: tuple[str, ...]
    light_resource: str
    dark_resource: str
    applied_mode: str
    reverted_by_update: bool
    message: str = ""


class LockScreenThemeService:
    """Discover, backup, change, and restore the lock-screen shell resource."""

    def __init__(self, *, mode_dirs: tuple[Path, ...] | None = None, data_dir: Path | None = None, helper_path: Path | None = None):
        self._injected_mode_dirs = mode_dirs is not None
        self.mode_dirs = mode_dirs or (
            Path("/usr/share/gnome-shell/modes"),
            Path("/usr/local/share/gnome-shell/modes"),
        )
        if data_dir is None:
            base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
            data_dir = base / "zorin-desktop-studio" / "lock-screen"
        self.data_dir = data_dir
        self.state_path = data_dir / "theme-state.json"
        self.backup_dir = data_dir / "backups"
        self.lock_path = data_dir / ".theme.lock"
        self.helper_path = helper_path or Path("/usr/lib/zorin-icon-settings/zorin-lock-screen-helper")

    def _gnome_version(self) -> str:
        if which_binary("gnome-shell") is None:
            return ""
        result = run_command(["gnome-shell", "--version"], timeout=5.0)
        return next((part for part in reversed(result.stdout.split()) if part[:1].isdigit()), "")

    def _mode_path(self) -> Path | None:
        os_info = _read_os_release()
        distro = os_info.get("ID", "").lower()
        if not self._injected_mode_dirs and not self._is_gnome_session():
            return None
        # These distributions use the GNOME mode layout this service knows how
        # to validate. Unknown distributions remain read-only by design.
        if distro not in {"zorin", "ubuntu", "debian", "pop", "linuxmint", "fedora", "opensuse-tumbleweed", "elementary", "neon"}:
            return None
        candidates = []
        for directory in self.mode_dirs:
            candidates.extend(sorted(directory.glob("*.json")))
        if not self._injected_mode_dirs:
            preferred_names = {f"{distro}.json"}
            if distro == "zorin":
                preferred_names.add("zorin.json")
            if distro == "ubuntu":
                preferred_names.add("ubuntu.json")
            preferred = [path for path in candidates if path.name in preferred_names]
            if len(preferred) != 1:
                return None
            candidates = preferred
        # Zorin's mode is preferred, while Ubuntu/other GNOME variants are
        # supported only when their mode exposes the same safe key.
        candidates.sort(key=lambda path: (0 if path.stem == "zorin" and distro == "zorin" else 1, str(path)))
        for path in candidates:
            if path.is_symlink() or not path.is_file():
                continue
            try:
                if path.resolve().parent not in {directory.resolve() for directory in self.mode_dirs}:
                    continue
            except OSError:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and isinstance(data.get("themeResourceName"), str):
                return path
        return None

    @staticmethod
    def _is_gnome_session() -> bool:
        desktop = " ".join((os.environ.get("XDG_CURRENT_DESKTOP", ""), os.environ.get("XDG_SESSION_DESKTOP", ""))).lower()
        return "gnome" in desktop or "zorin" in desktop or bool(which_binary("gnome-shell")) and not desktop

    def _themes(self, current: str) -> tuple[str, ...]:
        roots = (Path("/usr/share/gnome-shell"), Path("/usr/local/share/gnome-shell"))
        found: set[str] = {current} if current else set()
        for root in roots:
            if root.is_dir():
                for path in root.rglob("*.gresource"):
                    if path.is_symlink() or not path.is_file() or path.name != "gnome-shell-theme.gresource":
                        continue
                    relative = str(path.relative_to(root))
                    if self._resource_is_shell_theme(path):
                        found.add(relative)
        return tuple(sorted(item for item in found if item))

    @staticmethod
    def _resource_is_shell_theme(path: Path) -> bool:
        """Reject unrelated gresources when GLib's gresource inspector is available."""
        inspector = which_binary("gresource")
        if inspector is None:
            return True
        result = run_command([inspector, "list", str(path)], timeout=5.0)
        if not result.ok:
            return False
        listing = result.stdout.lower()
        return "/org/gnome/shell/theme/gnome-shell.css" in listing or "shell-theme.css" in listing or "gnome-shell-theme" in listing

    def _desktop_shell_resource(self, themes: tuple[str, ...]) -> str:
        """Resolve the optional User Themes Shell resource, not GTK settings."""
        binary = which_binary("gsettings")
        if binary is None:
            return ""
        result = run_command([binary, "get", "org.gnome.shell.extensions.user-theme", "name"], timeout=5.0)
        if not result.ok:
            return ""
        try:
            theme_name = shlex.split(result.stdout.strip())[0]
        except (IndexError, ValueError):
            return ""
        if not theme_name:
            return ""
        matches = [item for item in themes if theme_name.casefold() in Path(item).parent.name.casefold()]
        return matches[0] if len(matches) == 1 else ""

    @staticmethod
    def _colour_resource(themes: tuple[str, ...], colour: str) -> str:
        candidates = [item for item in themes if colour in item.lower()]
        return candidates[0] if candidates else ""

    @staticmethod
    def _theme_family(resource: str) -> str:
        value = resource.rsplit("/", 2)[-2] if "/" in resource else resource
        for suffix in ("-light", "-dark", "_light", "_dark"):
            if value.lower().endswith(suffix):
                return value[: -len(suffix)].lower()
        return value.lower()

    def _paired_resource(self, themes: tuple[str, ...], current: str, colour: str) -> str:
        family = self._theme_family(current)
        candidates = [item for item in themes if colour in item.lower() and self._theme_family(item) == family]
        return candidates[0] if len(candidates) == 1 else ""

    def _read_state(self) -> LockScreenThemeState | None:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or int(raw.get("schema_version", 0)) != 2:
                return None
            return LockScreenThemeState(
                schema_version=2,
                mode=str(raw.get("mode", "default")),
                target=str(raw.get("target", "")),
                target_id=str(raw.get("target_id", "")),
                original_resource=str(raw.get("original_resource", "")),
                applied_resource=str(raw.get("applied_resource", "")),
                original_digest=str(raw.get("original_digest", "")),
                applied_digest=str(raw.get("applied_digest", "")),
                backup_path=str(raw.get("backup_path", "")),
            )
        except (OSError, ValueError, TypeError):
            return None

    def inspect(self) -> LockScreenThemeStatus:
        os_info = _read_os_release()
        mode_path = self._mode_path()
        distro_id = os_info.get("ID", "unknown")
        distro_name = os_info.get("PRETTY_NAME") or os_info.get("NAME", "Linux")
        if mode_path is None:
            return LockScreenThemeStatus(False, distro_id, distro_name, self._gnome_version(), "", "", "", (), "", "", "", False, "No supported GNOME mode file was found.")
        try:
            data = json.loads(mode_path.read_text(encoding="utf-8"))
            current = str(data["themeResourceName"])
        except (OSError, ValueError, KeyError, TypeError):
            return LockScreenThemeStatus(False, distro_id, distro_name, self._gnome_version(), str(mode_path), "", "", (), "", "", "", False, "The GNOME mode file is not valid JSON.")
        themes = self._themes(current)
        state = self._read_state()
        applied = state.applied_resource if state and state.target == str(mode_path) else ""
        reverted = bool(applied and current != applied)
        original = state.original_resource if state and state.target == str(mode_path) else current
        applied_mode = state.mode if state and state.target == str(mode_path) and not reverted else "default"
        return LockScreenThemeStatus(True, distro_id, distro_name, self._gnome_version(), str(mode_path), current, original, themes, self._paired_resource(themes, current, "light"), self._paired_resource(themes, current, "dark"), applied_mode, reverted, "")

    def _write_privileged(self, target: Path, resource: str, content: str, *, restore: bool = False) -> None:
        # Injected temporary mode directories are used only by tests. Production
        # system paths require the packaged, fixed-scope root helper.
        if self._injected_mode_dirs and not str(target).startswith(("/usr/", "/etc/")):
            atomic_write_text(target, content, mode=target.stat().st_mode & 0o777)
            return
        if not self._trusted_helper():
            raise PermissionError("The trusted lock-screen helper is not installed; system theme changes are read-only.")
        target_id = target.name
        command = ["pkexec", str(self.helper_path), "restore", "--mode-id", target_id] if restore else ["pkexec", str(self.helper_path), "apply", "--mode-id", target_id, "--resource", resource]
        result = run_command(command, timeout=30.0)
        if not result.ok:
            raise PermissionError(result.stderr or result.stdout or "Authorization was cancelled.")

    def _transaction(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        handle = self.lock_path.open("a+")
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        return handle

    def can_write(self, status: LockScreenThemeStatus | None = None) -> bool:
        """Return whether this service has a safe writer for the target."""
        status = status or self.inspect()
        if not status.supported:
            return False
        if self._injected_mode_dirs and not status.mode_path.startswith(("/usr/", "/etc/")):
            return True
        if which_binary("gresource") is None:
            return False
        return self._trusted_helper()

    def _trusted_helper(self) -> bool:
        """Accept only the root-owned packaged helper and trusted parents."""
        try:
            path = self.helper_path.resolve(strict=True)
            stat = path.stat()
            if stat.st_uid != 0 or stat.st_mode & 0o022 or not os.access(path, os.X_OK):
                return False
            parent = path.parent
            while parent != Path("/"):
                parent_stat = parent.stat()
                if parent_stat.st_uid != 0 or parent_stat.st_mode & 0o022:
                    return False
                parent = parent.parent
            return path == Path("/usr/lib/zorin-icon-settings/zorin-lock-screen-helper")
        except OSError:
            return False

    def apply(self, mode: str) -> LockScreenThemeStatus:
        lock = self._transaction()
        try:
            return self._apply_locked(mode)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()

    def _apply_locked(self, mode: str) -> LockScreenThemeStatus:
        status = self.inspect()
        if not status.supported:
            raise RuntimeError(status.message or "Lock-screen theme is unsupported on this system.")
        if mode not in {"default", "desktop", "light", "dark"}:
            raise ValueError(f"Unknown lock-screen theme mode: {mode}")
        resource = status.original_resource if mode == "default" else (self._desktop_shell_resource(status.themes) if mode == "desktop" else (status.light_resource if mode == "light" else status.dark_resource))
        if not resource:
            raise RuntimeError(f"No {mode} GNOME Shell theme resource was detected.")
        target = Path(status.mode_path)
        data: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
        previous = self._read_state()
        if previous is None or previous.target != str(target):
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()[:16]
            backup = self.backup_dir / f"{target.name}.{digest}.json"
            atomic_write_text(backup, target.read_text(encoding="utf-8"))
            original = status.current_resource
            backup_path = str(backup)
            original_digest = digest
        else:
            original, backup_path = previous.original_resource, previous.backup_path
            original_digest = previous.original_digest
        data["themeResourceName"] = resource
        content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        self._write_privileged(target, resource, content)
        atomic_write_json(self.state_path, {"schema_version": 2, "mode": mode, "target": str(target), "target_id": target.name, "original_resource": original, "applied_resource": resource, "original_digest": original_digest, "applied_digest": hashlib.sha256(content.encode("utf-8")).hexdigest(), "backup_path": backup_path})
        return self.inspect()

    def restore(self) -> LockScreenThemeStatus:
        lock = self._transaction()
        try:
            return self._restore_locked()
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()

    def _restore_locked(self) -> LockScreenThemeStatus:
        status = self.inspect()
        if not status.supported:
            raise RuntimeError(status.message or "Lock-screen theme is unsupported on this system.")
        state = self._read_state()
        target = Path(status.mode_path)
        if self._injected_mode_dirs:
            if state is None or state.target != status.mode_path or not state.original_resource:
                raise RuntimeError("No verified lock-screen theme transaction is available to restore.")
        else:
            # The root helper owns the authoritative transaction state.  A
            # missing, stale, or malformed user-side cache must not prevent a
            # safe restore through the fixed-scope privileged helper.
            state = state if state and state.target == status.mode_path else None
        if self._injected_mode_dirs:
            data = json.loads(target.read_text(encoding="utf-8"))
            data["themeResourceName"] = state.original_resource
            content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            self._write_privileged(target, state.original_resource, content, restore=True)
        else:
            self._write_privileged(target, "", "", restore=True)
        self.state_path.unlink(missing_ok=True)
        return self.inspect()
