#!/usr/bin/python3
"""Root-owned, fixed-scope GNOME lock-screen mode helper.

This helper intentionally accepts identifiers, not filesystem paths or JSON.
It is installed under /usr/lib by the Debian package and invoked through
Polkit's pkexec authorization prompt.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import tempfile

MODE_DIRS = (Path("/usr/share/gnome-shell/modes"), Path("/usr/local/share/gnome-shell/modes"))
SHELL_ROOTS = (Path("/usr/share/gnome-shell"), Path("/usr/local/share/gnome-shell"))
MODE_ID = re.compile(r"^[A-Za-z0-9_.-]+\.json$")


def _trusted_directory(path: Path) -> bool:
    """Require every component under /usr to be a root-owned, non-writable dir."""
    try:
        current = path.resolve(strict=True)
    except OSError:
        return False
    if not current.is_dir() or not str(current).startswith("/usr/"):
        return False
    while current != Path("/"):
        try:
            stat = current.lstat()
        except OSError:
            return False
        if not current.is_dir() or stat.st_uid != 0 or stat.st_mode & 0o022:
            return False
        current = current.parent
    return True


def _mode_path(mode_id: str) -> Path:
    if not MODE_ID.fullmatch(mode_id):
        raise ValueError("invalid mode identifier")
    matches = []
    for directory in MODE_DIRS:
        if not _trusted_directory(directory):
            continue
        candidate = directory / mode_id
        if candidate.is_file() and not candidate.is_symlink():
            matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("mode is missing or ambiguous")
    target = matches[0]
    stat = target.stat()
    if stat.st_uid != 0:
        raise ValueError("mode is not root-owned")
    return target


def _resource_path(resource: str) -> Path:
    path = Path(resource)
    if path.is_absolute() or ".." in path.parts or path.name != "gnome-shell-theme.gresource":
        raise ValueError("invalid theme resource identifier")
    matches = []
    for root in SHELL_ROOTS:
        if not _trusted_directory(root):
            continue
        candidate = root / path
        if candidate.is_file() and not candidate.is_symlink():
            matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("theme resource is missing or ambiguous")
    return matches[0]


def _write(mode: Path, resource: str) -> None:
    if not _trusted_directory(mode.parent):
        raise ValueError("mode directory is not trusted")
    before = mode.stat()
    if before.st_uid != 0 or before.st_mode & 0o022:
        raise ValueError("mode permissions are not trusted")
    data = json.loads(mode.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("themeResourceName"), str):
        raise ValueError("mode JSON has no supported themeResourceName field")
    _resource_path(resource)
    data["themeResourceName"] = resource
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    original_mode = before.st_mode & 0o777
    with tempfile.NamedTemporaryFile(dir=mode.parent, prefix=f".{mode.name}.", suffix=".tmp", delete=False) as handle:
        staged = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.chmod(staged, original_mode)
        os.chown(staged, 0, before.st_gid)
        current = mode.stat()
        if (current.st_dev, current.st_ino, current.st_uid) != (before.st_dev, before.st_ino, 0):
            raise ValueError("mode changed while preparing update")
        os.replace(staged, mode)
        directory_fd = os.open(mode.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        staged.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("apply",))
    parser.add_argument("--mode-id", required=True)
    parser.add_argument("--resource", required=True)
    args = parser.parse_args()
    _write(_mode_path(args.mode_id), args.resource)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
