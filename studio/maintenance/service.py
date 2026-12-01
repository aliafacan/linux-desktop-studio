"""Safe maintenance scanner, confirmed cleanup executor, and real health checks."""

from __future__ import annotations

import os
from pathlib import Path
import shutil

from studio.core.capabilities import detect_capabilities
from studio.maintenance.models import CleanupCandidate, CleanupResult, HealthCheckItem


def _dir_stats(root: Path) -> tuple[tuple[str, ...], int, int]:
    if not root.is_dir():
        return (), 0, 0
    files: list[str] = []
    total_bytes = 0
    for item in root.rglob("*"):
        if item.is_symlink():
            continue
        if item.is_file():
            try:
                total_bytes += item.stat().st_size
                files.append(str(item))
            except OSError:
                continue
    return tuple(files), len(files), total_bytes


def scan_cleanup_candidates(
    *,
    cache_home: Path | None = None,
    data_home: Path | None = None,
    keep_recent_rollbacks: int = 5,
) -> list[CleanupCandidate]:
    """Scan safe cleanup candidates with exact file lists and byte estimates."""
    c_home = cache_home or Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    d_home = data_home or Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))

    candidates: list[CleanupCandidate] = []

    studio_cache = c_home / "zorin-desktop-studio"
    files, count, size = _dir_stats(studio_cache)
    if count > 0:
        candidates.append(
            CleanupCandidate(
                candidate_id="studio_cache",
                owner_app="Zorin Desktop Studio",
                title="Desktop Studio temporary cache",
                paths=files,
                file_count=count,
                estimated_bytes=size,
                risk_level="low",
            )
        )

    rb_dir = d_home / "zorin-desktop-studio" / "rollbacks"
    if rb_dir.is_dir():
        snaps = sorted(rb_dir.glob("rb-*.json"), reverse=True)
        stale = snaps[max(0, keep_recent_rollbacks) :]
        if stale:
            stale_bytes = sum(p.stat().st_size for p in stale if p.is_file())
            candidates.append(
                CleanupCandidate(
                    candidate_id="stale_rollbacks",
                    owner_app="Zorin Desktop Studio",
                    title=f"Old profile rollback snapshots (keeping newest {keep_recent_rollbacks})",
                    paths=tuple(str(p) for p in stale),
                    file_count=len(stale),
                    estimated_bytes=stale_bytes,
                    risk_level="medium",
                )
            )

    thumb_cache = c_home / "thumbnails"
    t_files, t_count, t_size = _dir_stats(thumb_cache)
    if t_count > 0:
        candidates.append(
            CleanupCandidate(
                candidate_id="user_thumbnails",
                owner_app="Desktop Thumbnail Cache",
                title="Regenerable user thumbnail cache",
                paths=t_files,
                file_count=t_count,
                estimated_bytes=t_size,
                risk_level="low",
            )
        )

    return candidates


def execute_cleanup(candidate: CleanupCandidate, *, confirmed: bool = False) -> CleanupResult:
    """Delete only the explicitly previewed files after explicit user confirmation."""
    if not confirmed:
        raise PermissionError("Explicit user confirmation is required before deleting files.")

    deleted = 0
    freed = 0
    errors: list[str] = []
    for raw_path in candidate.paths:
        p = Path(raw_path)
        if p.is_symlink() or not p.is_file():
            continue
        try:
            sz = p.stat().st_size
            p.unlink()
            deleted += 1
            freed += sz
        except OSError as exc:
            errors.append(f"{p.name}: {exc}")
    return CleanupResult(
        candidate_id=candidate.candidate_id,
        deleted_files=deleted,
        freed_bytes=freed,
        errors=tuple(errors),
    )


def collect_health_checks(*, root_mount: Path = Path("/")) -> list[HealthCheckItem]:
    """Run factual, non-scored system health checks."""
    checks: list[HealthCheckItem] = []
    try:
        usage = shutil.disk_usage(root_mount)
        used_pct = (usage.used / usage.total) * 100.0 if usage.total > 0 else 0.0
        status = "error" if used_pct >= 95.0 else ("warning" if used_pct >= 85.0 else "ok")
        checks.append(
            HealthCheckItem(
                check_id="disk_root",
                status=status,
                summary=f"Root filesystem usage: {used_pct:.1f}%",
                detail=f"{usage.free / (1024 ** 3):.1f} GiB free",
                usage_percent=used_pct,
                free_bytes=usage.free,
            )
        )
    except OSError as exc:
        checks.append(HealthCheckItem("disk_root", "warning", "Could not inspect root disk usage", str(exc)))

    caps = detect_capabilities()
    if not caps.gsettings_available:
        checks.append(HealthCheckItem("gsettings", "warning", "gsettings CLI not found"))
    else:
        checks.append(HealthCheckItem("gsettings", "ok", "GSettings available"))

    if not caps.systemd_available:
        checks.append(HealthCheckItem("systemd", "info", "systemd user session not detected"))
    else:
        checks.append(HealthCheckItem("systemd", "ok", "systemd active"))

    return checks
