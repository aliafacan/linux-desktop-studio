"""Single-instance flock and crash-safe pause contract for DesktopWatcher."""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import time

from studio.core.atomic_io import atomic_write_json


def _runtime_dir() -> Path:
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg:
        return Path(xdg)
    return Path("/tmp")


class WatcherInstanceLock:
    """Inter-process exclusive non-blocking lock for DesktopWatcher."""

    def __init__(self, lock_path: Path | None = None):
        if lock_path is not None:
            self.lock_path = lock_path
        else:
            uid = os.getuid()
            self.lock_path = _runtime_dir() / f"zorin-desktop-studio-watcher-{uid}.lock"
        self._fd: int | None = None

    def acquire(self) -> bool:
        if self._fd is not None:
            return True
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None


class WatcherPauseController:
    """Crash-safe temporary pause contract for future profile restore."""

    def __init__(self, pause_path: Path | None = None):
        if pause_path is not None:
            self.pause_path = pause_path
        else:
            uid = os.getuid()
            self.pause_path = _runtime_dir() / f"zorin-desktop-studio-watcher-{uid}.pause"

    def pause(self, ttl_seconds: float = 30.0) -> None:
        payload = {
            "pid": os.getpid(),
            "expires_at": time.time() + max(1.0, min(ttl_seconds, 120.0)),
        }
        atomic_write_json(self.pause_path, payload, mode=0o600)

    def resume(self) -> None:
        try:
            self.pause_path.unlink(missing_ok=True)
        except OSError:
            pass

    def is_paused(self) -> bool:
        if not self.pause_path.is_file():
            return False
        try:
            data = json.loads(self.pause_path.read_text(encoding="utf-8"))
            expires_at = float(data.get("expires_at", 0.0))
            pid = int(data.get("pid", 0))
        except (OSError, ValueError, TypeError):
            self.resume()
            return False

        if time.time() >= expires_at:
            self.resume()
            return False

        if pid > 0 and not Path(f"/proc/{pid}").exists():
            self.resume()
            return False

        return True
