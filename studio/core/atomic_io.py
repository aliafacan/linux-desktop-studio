"""Atomic file I/O and path-safety helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any


class UnsafePathError(ValueError):
    """Raised when a path violates symlink or directory containment rules."""


def ensure_no_symlink_components(path: Path, *, stop_at: Path | None = None) -> None:
    """Reject symbolic links along `path` up to `stop_at` (or filesystem root)."""
    resolved_stop = stop_at.resolve() if stop_at is not None else None
    for component in (path, *path.parents):
        if component.is_symlink():
            raise UnsafePathError(f"Symbolic link not allowed: {component}")
        if resolved_stop is not None and component.resolve() == resolved_stop:
            break


def safe_resolve_under(base_dir: Path, candidate: Path) -> Path:
    """Ensure `candidate` resolves inside `base_dir` without symlink traversal."""
    base_resolved = base_dir.resolve()
    ensure_no_symlink_components(candidate, stop_at=base_resolved)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise UnsafePathError(f"Path escapes base directory: {candidate}") from exc
    return resolved


def atomic_write_text(
    path: Path,
    content: str,
    *,
    mode: int = 0o644,
    allow_symlink: bool = False,
) -> None:
    """Atomically write UTF-8 text using a sibling temp file, fsync, and replace."""
    if not allow_symlink and path.is_symlink():
        raise UnsafePathError(f"Refusing to overwrite symbolic link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, mode)
        tmp_path.replace(path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def atomic_write_json(path: Path, value: Any, *, mode: int = 0o600) -> None:
    """Atomically serialize `value` as UTF-8 JSON."""
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(path, payload, mode=mode)
