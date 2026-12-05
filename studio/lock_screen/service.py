"""Safe GNOME lock-screen theme configuration.

The service edits only a detected GNOME mode file containing
``themeResourceName``.  It never copies or modifies a system extension.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from studio.core.atomic_io import atomic_write_json, atomic_write_text
from studio.core.capabilities import _read_os_release
from studio.core.commands import run_command, which_binary


@dataclass(frozen=True)
class LockScreenThemeState:
    mode: str
    target: str
    original_resource: str
    applied_resource: str
    backup_path: str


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

    def __init__(self, *, mode_dirs: tuple[Path, ...] | None = None, data_dir: Path | None = None):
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

    def _gnome_version(self) -> str:
        if which_binary("gnome-shell") is None:
            return ""
        result = run_command(["gnome-shell", "--version"], timeout=5.0)
        return next((part for part in reversed(result.stdout.split()) if part[:1].isdigit()), "")

    def _mode_path(self) -> Path | None:
        os_info = _read_os_release()
        distro = os_info.get("ID", "").lower()
        # These distributions use the GNOME mode layout this service knows how
        # to validate. Unknown distributions remain read-only by design.
        if distro not in {"zorin", "ubuntu", "debian", "pop", "linuxmint", "fedora", "opensuse-tumbleweed", "elementary", "neon"}:
            return None
        candidates = []
        for directory in self.mode_dirs:
            candidates.extend(sorted(directory.glob("*.json")))
        # Zorin's mode is preferred, while Ubuntu/other GNOME variants are
        # supported only when their mode exposes the same safe key.
        candidates.sort(key=lambda path: (0 if path.stem == "zorin" and distro == "zorin" else 1, str(path)))
        for path in candidates:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and isinstance(data.get("themeResourceName"), str):
                return path
        return None

    def _themes(self, current: str) -> tuple[str, ...]:
        roots = (Path("/usr/share/gnome-shell"), Path("/usr/local/share/gnome-shell"))
        found: set[str] = {current} if current else set()
        for root in roots:
            if root.is_dir():
                found.update(str(path.relative_to(root)) for path in root.rglob("*.gresource"))
        return tuple(sorted(item for item in found if item))

    @staticmethod
    def _colour_resource(themes: tuple[str, ...], colour: str) -> str:
        candidates = [item for item in themes if colour in item.lower()]
        return candidates[0] if candidates else ""

    def _read_state(self) -> LockScreenThemeState | None:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return LockScreenThemeState(**{key: str(raw.get(key, "")) for key in LockScreenThemeState.__dataclass_fields__})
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
        return LockScreenThemeStatus(True, distro_id, distro_name, self._gnome_version(), str(mode_path), current, original, themes, self._colour_resource(themes, "light"), self._colour_resource(themes, "dark"), applied_mode, reverted, "")

    def _write_privileged(self, target: Path, content: str) -> None:
        if os.access(target, os.W_OK):
            atomic_write_text(target, content, mode=target.stat().st_mode & 0o777)
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.data_dir, delete=False) as handle:
            staged = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            result = run_command(["pkexec", "install", "-m", "0644", str(staged), str(target)], timeout=30.0)
            if not result.ok:
                raise PermissionError(result.stderr or result.stdout or "Authorization was cancelled.")
        finally:
            staged.unlink(missing_ok=True)

    def apply(self, mode: str) -> LockScreenThemeStatus:
        status = self.inspect()
        if not status.supported:
            raise RuntimeError(status.message or "Lock-screen theme is unsupported on this system.")
        if mode not in {"default", "desktop", "light", "dark"}:
            raise ValueError(f"Unknown lock-screen theme mode: {mode}")
        resource = status.original_resource if mode == "default" else (status.current_resource if mode == "desktop" else (status.light_resource if mode == "light" else status.dark_resource))
        if not resource:
            raise RuntimeError(f"No {mode} GNOME Shell theme resource was detected.")
        target = Path(status.mode_path)
        data: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
        if not self.state_path.exists() or self._read_state() is None or self._read_state().target != str(target):
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()[:16]
            backup = self.backup_dir / f"{target.name}.{digest}.json"
            atomic_write_text(backup, target.read_text(encoding="utf-8"))
            original = status.current_resource
            backup_path = str(backup)
        else:
            previous = self._read_state()
            original, backup_path = previous.original_resource, previous.backup_path
        data["themeResourceName"] = resource
        self._write_privileged(target, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        atomic_write_json(self.state_path, {"mode": mode, "target": str(target), "original_resource": original, "applied_resource": resource, "backup_path": backup_path})
        return self.inspect()

    def restore(self) -> LockScreenThemeStatus:
        status = self.inspect()
        if not status.supported:
            raise RuntimeError(status.message or "Lock-screen theme is unsupported on this system.")
        state = self._read_state()
        if state and state.backup_path and Path(state.backup_path).is_file():
            content = Path(state.backup_path).read_text(encoding="utf-8")
        else:
            data = json.loads(Path(status.mode_path).read_text(encoding="utf-8"))
            data["themeResourceName"] = status.original_resource or status.current_resource
            content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        self._write_privileged(Path(status.mode_path), content)
        self.state_path.unlink(missing_ok=True)
        return self.inspect()
