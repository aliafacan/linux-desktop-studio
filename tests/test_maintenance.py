"""Unit tests for safe System Maintenance & Health Center."""

from __future__ import annotations

from pathlib import Path

import pytest

from studio.maintenance import collect_health_checks, execute_cleanup, scan_cleanup_candidates


def test_scan_and_confirmed_cleanup_only_removes_previewed_files(tmp_path: Path) -> None:
    cache_home = tmp_path / "cache"
    data_home = tmp_path / "data"
    studio_cache = cache_home / "zorin-desktop-studio"
    studio_cache.mkdir(parents=True)
    (studio_cache / "tmp1.json").write_bytes(b"a" * 100)
    (studio_cache / "tmp2.json").write_bytes(b"b" * 200)

    rb_dir = data_home / "zorin-desktop-studio" / "rollbacks"
    rb_dir.mkdir(parents=True)
    for i in range(7):
        (rb_dir / f"rb-20261201-00000{i}.json").write_text("{}", encoding="utf-8")

    candidates = scan_cleanup_candidates(
        cache_home=cache_home,
        data_home=data_home,
        keep_recent_rollbacks=5,
    )
    by_id = {c.candidate_id: c for c in candidates}
    assert by_id["studio_cache"].file_count == 2
    assert by_id["studio_cache"].estimated_bytes == 300
    assert by_id["stale_rollbacks"].file_count == 2

    with pytest.raises(PermissionError):
        execute_cleanup(by_id["studio_cache"], confirmed=False)

    res = execute_cleanup(by_id["studio_cache"], confirmed=True)
    assert res.deleted_files == 2
    assert res.freed_bytes == 300
    assert not (studio_cache / "tmp1.json").exists()


def test_collect_health_checks_returns_factual_items(tmp_path: Path) -> None:
    checks = collect_health_checks(root_mount=tmp_path)
    assert any(c.check_id == "disk_root" for c in checks)
    assert all(c.status in ("ok", "warning", "error", "info") for c in checks)
