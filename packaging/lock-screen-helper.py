#!/usr/bin/python3
"""Root-owned, fixed-scope GNOME lock-screen mode helper.

The application passes identifiers only. This process revalidates every path,
serializes privileged operations with a root-owned lock, and keeps its
transaction metadata outside the user's writable data directory.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

MODE_DIRS = (Path("/usr/share/gnome-shell/modes"), Path("/usr/local/share/gnome-shell/modes"))
SHELL_ROOTS = (Path("/usr/share/gnome-shell"), Path("/usr/local/share/gnome-shell"))
STATE_DIR = Path("/var/lib/zorin-icon-settings")
LOCK_PATH = Path("/run/zorin-icon-settings/lock-screen.lock")
GRESOURCE = Path("/usr/bin/gresource")
MODE_ID = re.compile(r"^[A-Za-z0-9_.-]+\.json$")


def _trusted_directory(path: Path) -> bool:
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


def _trusted_system_directory(path: Path, roots: tuple[Path, ...]) -> bool:
    """Validate a root-owned directory and every parent up to an allowed root."""
    try:
        current = path.resolve(strict=True)
    except OSError:
        return False
    if not current.is_dir() or not any(current == root or root in current.parents for root in roots):
        return False
    while True:
        try:
            entry = current.lstat()
        except OSError:
            return False
        if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != 0 or entry.st_mode & 0o022:
            return False
        if current in roots:
            return True
        current = current.parent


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
    if stat.st_uid != 0 or stat.st_mode & 0o022:
        raise ValueError("mode is not root-owned and protected")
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
        parent = candidate.parent
        if not _trusted_directory(parent):
            continue
        if candidate.is_file() and not candidate.is_symlink():
            stat = candidate.stat()
            if stat.st_uid == 0 and not stat.st_mode & 0o022:
                matches.append(candidate)
    if len(matches) != 1:
        raise ValueError("theme resource is missing or ambiguous")
    return matches[0]


def _is_shell_theme(resource: Path) -> bool:
    # GNOME Shell resources expose this canonical path. Avoid spawning an
    # untrusted executable from a privileged process; inspect the binary only
    # when the optional system tool is already available at a fixed path.
    inspector = GRESOURCE
    if not inspector.is_file() or inspector.is_symlink():
        return False
    inspector_stat = inspector.stat()
    if inspector_stat.st_uid != 0 or inspector_stat.st_mode & 0o022:
        return False
    import subprocess
    result = subprocess.run([str(inspector), "list", str(resource)], capture_output=True, text=True, timeout=5, check=False)
    if result.returncode != 0:
        return False
    listing = result.stdout.lower()
    return "/org/gnome/shell/theme/gnome-shell.css" in listing or "shell-theme.css" in listing


def _state_directory() -> None:
    if STATE_DIR.exists() and STATE_DIR.is_symlink():
        raise ValueError("state directory must not be a symbolic link")
    STATE_DIR.mkdir(mode=0o755, parents=True, exist_ok=True)
    if not _trusted_system_directory(STATE_DIR, (Path("/var"),)):
        raise ValueError("state directory is not trusted")
    os.chown(STATE_DIR, 0, 0)
    os.chmod(STATE_DIR, 0o755)


def _transaction_lock():
    if LOCK_PATH.parent.exists() and LOCK_PATH.parent.is_symlink():
        raise ValueError("lock directory must not be a symbolic link")
    if not _trusted_system_directory(LOCK_PATH.parent.parent, (Path("/run"), Path("/var/run"))):
        raise ValueError("lock parent is not trusted")
    LOCK_PATH.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    if not _trusted_system_directory(LOCK_PATH.parent, (Path("/run"), Path("/var/run"))):
        raise ValueError("lock directory is not trusted")
    try:
        descriptor = os.open(
            LOCK_PATH,
            os.O_CREAT | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW,
            0o600,
        )
    except OSError as exc:
        raise ValueError("lock file is not trusted") from exc
    try:
        lock_stat = os.fstat(descriptor)
        if lock_stat.st_uid != 0 or stat.S_IMODE(lock_stat.st_mode) != 0o600 or not stat.S_ISREG(lock_stat.st_mode):
            raise ValueError("lock file is not trusted")
        handle = os.fdopen(descriptor, "a+")
    except BaseException:
        os.close(descriptor)
        raise
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    return handle


def _read_json(mode: Path) -> tuple[dict, bytes]:
    before = mode.read_bytes()
    value = json.loads(before.decode("utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("themeResourceName"), str):
        raise ValueError("mode JSON has no supported themeResourceName field")
    return value, before


def _atomic_write(mode: Path, payload: bytes, original_stat) -> None:
    with tempfile.NamedTemporaryFile(dir=mode.parent, prefix=f".{mode.name}.", suffix=".tmp", delete=False) as handle:
        staged = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.chmod(staged, original_stat.st_mode & 0o777)
        os.chown(staged, 0, original_stat.st_gid)
        current = mode.stat()
        if (current.st_dev, current.st_ino, current.st_uid) != (original_stat.st_dev, original_stat.st_ino, 0):
            raise ValueError("mode changed while preparing update")
        os.replace(staged, mode)
        directory_fd = os.open(mode.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        if mode.read_bytes() != payload:
            raise OSError("mode verification failed after atomic write")
    finally:
        staged.unlink(missing_ok=True)


def _state_path(mode_id: str) -> Path:
    if not MODE_ID.fullmatch(mode_id):
        raise ValueError("invalid state mode identifier")
    return STATE_DIR / f"{mode_id}.state.json"


def _read_state(mode_id: str) -> dict | None:
    path = _state_path(mode_id)
    try:
        _state_directory()
        if path.is_symlink():
            return None
        stat = path.stat()
        if stat.st_uid != 0 or stat.st_mode & 0o077:
            return None
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("schema_version") != 1 or value.get("target_id") != mode_id:
            return None
        if value.get("status") not in {"pending", "committed"}:
            return None
        return value
    except (OSError, ValueError, TypeError):
        return None


def _write_state(mode_id: str, value: dict) -> None:
    _state_directory()
    state_path = _state_path(mode_id)
    payload = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=STATE_DIR, prefix=".lock-screen-state.", delete=False) as handle:
        staged = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.chmod(staged, 0o600)
        os.chown(staged, 0, 0)
        os.replace(staged, state_path)
        directory_fd = os.open(STATE_DIR, os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        staged.unlink(missing_ok=True)


def _apply(mode: Path, resource: str) -> None:
    resource_path = _resource_path(resource)
    if not _is_shell_theme(resource_path):
        raise ValueError("resource is not a GNOME Shell theme")
    original_stat = mode.stat()
    data, before = _read_json(mode)
    previous = _read_state(mode.name)
    if not isinstance(previous, dict) or previous.get("target_id") != mode.name:
        original_resource = data["themeResourceName"]
    else:
        original_resource = previous.get("original_resource", data["themeResourceName"])
    data["themeResourceName"] = resource
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    pending = {
        "schema_version": 1,
        "status": "pending",
        "target_id": mode.name,
        "target": str(mode),
        "original_resource": original_resource,
        "applied_resource": resource,
        "original_digest": hashlib.sha256(before).hexdigest(),
        "applied_digest": hashlib.sha256(payload).hexdigest(),
    }
    # Write-ahead: a crash after this point leaves enough trusted data for the
    # next invocation to recover before accepting another change.
    _write_state(mode.name, pending)
    _atomic_write(mode, payload, original_stat)
    pending["status"] = "committed"
    _write_state(mode.name, pending)


def _restore(mode: Path) -> None:
    state = _read_state(mode.name)
    if state is None:
        raise ValueError("no trusted lock-screen transaction state")
    if state.get("status") not in {"pending", "committed"}:
        raise ValueError("lock-screen transaction state is invalid")
    try:
        original_resource = state["original_resource"]
    except KeyError as exc:
        raise ValueError("no trusted lock-screen transaction state") from exc
    if not isinstance(original_resource, str) or not original_resource:
        raise ValueError("trusted original resource is invalid")
    original_path = _resource_path(original_resource)
    if not _is_shell_theme(original_path):
        raise ValueError("trusted original resource is not a GNOME Shell theme")
    original_stat = mode.stat()
    data, before = _read_json(mode)
    current_digest = hashlib.sha256(before).hexdigest()
    original_digest = state.get("original_digest")
    applied_digest = state.get("applied_digest")
    # A pending transaction may have failed before the mode file was replaced.
    # In that case remove only the trusted transaction record and preserve the
    # package-provided JSON byte-for-byte.  Otherwise restore the trusted
    # resource while retaining all unrelated fields from the current file.
    if state.get("status") == "pending" and current_digest == original_digest:
        _state_path(mode.name).unlink(missing_ok=True)
        return
    if state.get("status") == "pending" and applied_digest and current_digest not in {applied_digest, original_digest}:
        # The package may have replaced the file while a transaction was
        # pending.  The helper still restores only the trusted resource field.
        pass
    data["themeResourceName"] = original_resource
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _atomic_write(mode, payload, original_stat)
    _state_path(mode.name).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("apply", "restore"))
    parser.add_argument("--mode-id", required=True)
    parser.add_argument("--resource")
    args = parser.parse_args()
    lock = _transaction_lock()
    try:
        # Resolve the target after taking the root-owned lock so a package
        # update cannot swap the selected mode between validation and write.
        mode = _mode_path(args.mode_id)
        if args.operation == "apply":
            if not args.resource:
                raise ValueError("resource is required")
            _apply(mode, args.resource)
        else:
            _restore(mode)
    finally:
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        lock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
