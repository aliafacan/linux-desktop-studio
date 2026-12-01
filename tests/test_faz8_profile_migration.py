"""End-to-end tests for Workspace Profiles migration, extension state restore, and rollback."""

from __future__ import annotations

from pathlib import Path

from studio.core.history import ActionHistoryStore
from studio.desktop.watcher_lock import WatcherPauseController
from studio.profiles.compatibility import check_profile_compatibility
from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.restore import ProfileRestoreService
from studio.profiles.rollback import RollbackStore
from studio.profiles.store import ProfileStore


def test_new_os_migration_with_extension_states_and_rollback(tmp_path: Path, monkeypatch) -> None:
    src_store = ProfileStore(tmp_path / "src_profiles")
    dst_store = ProfileStore(tmp_path / "dst_profiles")
    rb_store = RollbackStore(tmp_path / "rollbacks")
    history = ActionHistoryStore(tmp_path / "history.json")

    bundle = ProfileBundle(
        manifest=ProfileManifest(
            schema_version=1,
            profile_id="workstation-zorin",
            name="Workstation",
            description="Portable workspace",
            icon="user-desktop-symbolic",
            created_at="2026-12-01 00:00:00",
            updated_at="2026-12-01 00:00:00",
            app_version="3.0.0",
            source_distro="Zorin OS 17",
            desktop_env="zorin:GNOME",
            gnome_version="43.9",
            selected_components=("extensions/inventory.json", "extensions/settings.json"),
            component_schemas={"extensions/inventory.json": 1, "extensions/settings.json": 1},
        ),
        components={
            "extensions/inventory.json": {
                "schema": 1,
                "gnome_version": "43.9",
                "extensions": [
                    {"uuid": "installed@ext", "version": "1", "enabled": True},
                    {"uuid": "missing@ext", "version": "2", "enabled": True},
                ],
            },
            "extensions/settings.json": {
                "schema": 1,
                "enabled_extensions": ["installed@ext", "missing@ext"],
                "disabled_extensions": [],
            },
        },
    )

    exported = tmp_path / "workstation.zdsprofile"
    src_store.save_profile(bundle)
    src_store.export_profile_file("workstation-zorin", exported)

    imported = dst_store.import_profile_file(exported)
    compat = check_profile_compatibility(imported)
    assert compat.compatible is True

    # Simulate target OS having only installed@ext (currently disabled) and NOT missing@ext
    ext_state = {"installed@ext": False}
    monkeypatch.setattr(
        "studio.profiles.providers.extensions._list_installed_extensions",
        lambda: [{"uuid": "installed@ext", "version": "1", "scope": "user", "enabled": ext_state["installed@ext"], "path": "/tmp/x"}],
    )
    monkeypatch.setattr(
        "studio.extensions.manager.enable_extension",
        lambda uuid: (ext_state.__setitem__(uuid, True) or True, "enabled"),
    )
    monkeypatch.setattr(
        "studio.extensions.manager.disable_extension",
        lambda uuid: (ext_state.__setitem__(uuid, False) or True, "disabled"),
    )

    service = ProfileRestoreService(
        rollback_store=rb_store,
        history_store=history,
        pause_controller=WatcherPauseController(tmp_path / "pause.json"),
        apply_lock_path=tmp_path / "apply.lock",
    )
    report = service.apply_profile(imported, {"ext:installed@ext", "ext:missing@ext"})

    assert "ext:installed@ext" in report.succeeded
    assert "ext:missing@ext" in report.skipped  # Never auto-installed!
    assert ext_state["installed@ext"] is True

    # Verify rollback restores previous disabled state
    rb_ok, _ = rb_store.restore_rollback_point(report.rollback_id)
    assert "ext:installed@ext" in rb_ok
    assert ext_state["installed@ext"] is False
