"""Fault-injection tests for write-ahead profile rollback and crash recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.core.history import ActionHistoryStore
from studio.desktop.watcher_lock import WatcherPauseController
from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.restore import ConcurrentApplyError, ProfileRestoreService
from studio.profiles.rollback import RollbackStore


def _make_bundle() -> ProfileBundle:
    return ProfileBundle(
        manifest=ProfileManifest(
            schema_version=1,
            profile_id="wa-test",
            name="Write-Ahead Test",
            description="",
            icon="user-desktop-symbolic",
            created_at="2026-12-01 00:00:00",
            updated_at="2026-12-01 00:00:00",
            app_version="3.0.0",
            source_distro="Zorin OS",
            desktop_env="zorin:GNOME",
            gnome_version="46",
            selected_components=("gnome/appearance.json",),
            component_schemas={"gnome/appearance.json": 1},
        ),
        components={
            "gnome/appearance.json": {
                "entries": [
                    {
                        "schema": "org.gnome.desktop.interface",
                        "key": "color-scheme",
                        "type": "s",
                        "value": "prefer-dark",
                    }
                ]
            }
        },
    )


class _FakeGS:
    def __init__(self, initial: str = "default"):
        self.val = initial

    def read_key(self, _s: str, _k: str, path=None):
        return True, "s", self.val

    def write_key(self, _s: str, _k: str, _t: str, v, path=None):
        self.val = v


def _make_service(tmp_path: Path, gs: _FakeGS) -> ProfileRestoreService:
    return ProfileRestoreService(
        rollback_store=RollbackStore(tmp_path / "rollbacks"),
        history_store=ActionHistoryStore(tmp_path / "history.json"),
        pause_controller=WatcherPauseController(tmp_path / "pause.json"),
        gsettings_backend=gs,  # type: ignore[arg-type]
        apply_lock_path=tmp_path / "apply.lock",
    )


def test_write_ahead_snapshot_captured_before_apply(tmp_path: Path, monkeypatch) -> None:
    gs = _FakeGS("prefer-light")
    svc = _make_service(tmp_path, gs)
    bundle = _make_bundle()

    # Crash BEFORE any mutation runs (right after pause_controller.pause)
    monkeypatch.setattr(svc.pause_controller, "pause", lambda **_kw: (_ for _ in ()).throw(RuntimeError("pre-apply crash")))

    with pytest.raises(RuntimeError, match="pre-apply crash"):
        svc.apply_profile(bundle, {"org.gnome.desktop.interface.color-scheme"})

    pending = svc.detect_incomplete_restore()
    assert pending is not None
    snaps = svc.rollback_store.list_rollback_points()
    assert len(snaps) == 1
    raw = json.loads(Path(snaps[0].snapshot_path).read_text(encoding="utf-8"))
    # Previous state was captured BEFORE apply even started!
    assert raw["backups"]["gnome/appearance.json"]["entries"][0]["value"] == "prefer-light"


def test_recovery_preserves_pending_marker_on_failure_and_uses_lock(tmp_path: Path, monkeypatch) -> None:
    gs = _FakeGS("prefer-light")
    svc = _make_service(tmp_path, gs)
    bundle = _make_bundle()

    # Simulate crash after apply, before finalize
    monkeypatch.setattr(svc.history_store, "record", lambda **_kw: (_ for _ in ()).throw(RuntimeError("pre-finalize crash")))
    with pytest.raises(RuntimeError, match="pre-finalize crash"):
        svc.apply_profile(bundle, {"org.gnome.desktop.interface.color-scheme"})
    assert gs.val == "prefer-dark"
    assert svc.detect_incomplete_restore() is not None

    # If recovery fails, marker must NOT be deleted
    monkeypatch.setattr(svc.rollback_store, "restore_rollback_point", lambda *_a, **_kw: (_ for _ in ()).throw(OSError("disk error")))
    with pytest.raises(OSError, match="disk error"):
        svc.recover_incomplete_restore()
    assert svc.detect_incomplete_restore() is not None

    # Concurrent recovery blocked by apply lock
    assert svc._apply_lock.acquire()
    try:
        with pytest.raises(ConcurrentApplyError):
            svc.recover_incomplete_restore()
    finally:
        svc._apply_lock.release()


def test_corrupted_pending_restore_marker_handled_safely(tmp_path: Path) -> None:
    gs = _FakeGS()
    svc = _make_service(tmp_path, gs)
    svc.rollback_store.rollbacks_dir.mkdir(parents=True, exist_ok=True)
    svc.rollback_store.pending_marker_path().write_text("{corrupt", encoding="utf-8")
    assert svc.detect_incomplete_restore() is None

    svc.rollback_store.pending_marker_path().write_text(json.dumps({"profile_id": "x"}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing rollback_id"):
        svc.recover_incomplete_restore()
