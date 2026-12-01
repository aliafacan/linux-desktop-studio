"""Security hardening regression tests for Faz 3 (P0)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from studio.core.history import ActionHistoryStore
from studio.desktop.watcher_lock import WatcherPauseController
from studio.power.advanced_config import (
    PowerBackupStore,
    apply_grub_and_initramfs,
    rollback_latest_backup,
)
from studio.power.extension_manager import (
    HIBERNATE_EXT_UUID,
    install_extension_from_zip,
)
from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.restore import ProfileRestoreService
from studio.profiles.rollback import RollbackStore


def test_power_rollback_rejects_disallowed_target_and_external_backup(tmp_path: Path, monkeypatch) -> None:
    store = PowerBackupStore(base_dir=tmp_path / "backups")
    bdir = store.base_dir / "b1"
    bdir.mkdir(parents=True)
    bak = bdir / "shadow.bak"
    bak.write_text("root:x:0:0::/root:/bin/bash\n", encoding="utf-8")
    (bdir / "manifest.json").write_text(
        json.dumps(
            {
                "backup_id": "b1",
                "created_at": "2026-12-01 00:00:00",
                "backed_up_files": {"/etc/shadow": str(bak)},
                "created_files": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("studio.power.advanced_config.shutil.which", lambda _: "/usr/bin/pkexec")

    ok_default, msg_default = rollback_latest_backup(backup_store=store)
    assert not ok_default
    assert "disabled" in msg_default.lower()

    ok, msg = rollback_latest_backup(backup_store=store, allow_unverified_write=True)
    assert not ok
    assert "disallowed target" in msg.lower()

    # Now test untrusted backup source outside store.base_dir
    outside_bak = tmp_path / "outside.bak"
    outside_bak.write_text("evil", encoding="utf-8")
    (bdir / "manifest.json").write_text(
        json.dumps(
            {
                "backup_id": "b1",
                "created_at": "2026-12-01 00:00:00",
                "backed_up_files": {"/etc/default/grub": str(outside_bak)},
                "created_files": [],
            }
        ),
        encoding="utf-8",
    )
    ok2, msg2 = rollback_latest_backup(backup_store=store, allow_unverified_write=True)
    assert not ok2
    assert "untrusted backup source" in msg2.lower()


def test_apply_grub_auto_rolls_back_on_partial_failure(tmp_path: Path, monkeypatch) -> None:
    grub = tmp_path / "grub"
    grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\n', encoding="utf-8")
    resume_file = tmp_path / "resume"
    store = PowerBackupStore(base_dir=tmp_path / "backups")

    calls: list[list[str]] = []
    initramfs_calls = 0

    def fake_run(cmd, **_kwargs):
        nonlocal initramfs_calls
        calls.append(cmd)
        if cmd[:2] == ["pkexec", "update-initramfs"]:
            initramfs_calls += 1
            if initramfs_calls == 1:
                return SimpleNamespace(returncode=1, stdout="", stderr="initramfs failed")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("studio.power.advanced_config.shutil.which", lambda _: "/usr/bin/pkexec")
    monkeypatch.setattr("studio.power.advanced_config.subprocess.run", fake_run)

    ok, msg = apply_grub_and_initramfs(
        "1234-ABCD",
        grub_path=grub,
        initramfs_resume_path=resume_file,
        backup_store=store,
        allow_unverified_write=True,
    )
    assert not ok
    assert "auto-rollback succeeded" in msg
    assert any(c[:2] == ["pkexec", "rm"] for c in calls)


def _make_ext_zip(path: Path, meta: dict, extra_files: dict[str, bytes] | None = None) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("metadata.json", json.dumps(meta))
        for name, content in (extra_files or {}).items():
            zf.writestr(name, content)


def test_extension_zip_validation_enforces_uuid_version_and_limits(tmp_path: Path) -> None:
    target = tmp_path / "exts"

    bad_uuid_zip = tmp_path / "bad_uuid.zip"
    _make_ext_zip(bad_uuid_zip, {"uuid": "evil@example.com", "shell-version": ["46"]})
    with pytest.raises(ValueError, match="UUID mismatch"):
        install_extension_from_zip(bad_uuid_zip, target_dir=target)

    bad_ver_zip = tmp_path / "bad_ver.zip"
    _make_ext_zip(bad_ver_zip, {"uuid": HIBERNATE_EXT_UUID, "shell-version": ["42"]})
    with pytest.raises(ValueError, match="shell-version incompatible"):
        install_extension_from_zip(bad_ver_zip, target_dir=target, expected_shell_version="46.1")

    dup_zip = tmp_path / "dup.zip"
    with zipfile.ZipFile(dup_zip, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"uuid": HIBERNATE_EXT_UUID}))
        zf.writestr("metadata.json", json.dumps({"uuid": HIBERNATE_EXT_UUID}))
    with pytest.raises(ValueError, match="Duplicate zip member"):
        install_extension_from_zip(dup_zip, target_dir=target)

    good_zip = tmp_path / "good.zip"
    _make_ext_zip(
        good_zip,
        {"uuid": HIBERNATE_EXT_UUID, "shell-version": ["46"]},
        {"extension.js": b"// valid"},
    )
    dest = install_extension_from_zip(good_zip, target_dir=target, expected_shell_version="46.2")
    assert (dest / "metadata.json").is_file()
    assert (dest / "extension.js").is_file()


def test_profile_restore_persists_pending_marker_and_recovers_after_crash(tmp_path: Path, monkeypatch) -> None:
    rb_store = RollbackStore(tmp_path / "rollbacks")
    history = ActionHistoryStore(tmp_path / "history.json")
    service = ProfileRestoreService(
        rollback_store=rb_store,
        history_store=history,
        pause_controller=WatcherPauseController(tmp_path / "pause.json"),
        apply_lock_path=tmp_path / "apply.lock",
    )

    bundle = ProfileBundle(
        manifest=ProfileManifest(
            schema_version=1,
            profile_id="prof-1",
            name="Test Profile",
            description="Test",
            icon="user-desktop-symbolic",
            created_at="2026-12-01 00:00:00",
            updated_at="2026-12-01 00:00:00",
            app_version="3.0.0",
            source_distro="Zorin OS 17",
            desktop_env="zorin:GNOME",
            gnome_version="43",
            selected_components=("gnome/appearance.json", "gnome/shortcuts.json"),
            component_schemas={},
        ),
        components={
            "gnome/appearance.json": {"entries": [{"id": "g1", "schema": "org.gnome.desktop.interface", "key": "color-scheme", "value": "'prefer-dark'"}]},
            "gnome/shortcuts.json": {"bindings": [{"id": "s1"}], "custom": []},
        },
    )

    monkeypatch.setattr(
        "studio.profiles.restore.apply_gnome_entries",
        lambda *_args, **_kwargs: (["g1"], [], {"entries": [{"schema": "s", "key": "k", "value": "v"}]}),
    )

    def crash_shortcuts(*_args, **_kwargs):
        raise RuntimeError("simulated mid-apply crash")

    monkeypatch.setattr("studio.profiles.restore.apply_shortcuts", crash_shortcuts)

    with pytest.raises(RuntimeError, match="simulated mid-apply crash"):
        service.apply_profile(bundle, {"g1", "s1"})

    pending = service.detect_incomplete_restore()
    assert pending is not None
    assert pending["profile_id"] == "prof-1"

    monkeypatch.setattr(rb_store, "restore_rollback_point", lambda rid, **_kw: (["g1"], []))
    recovered = service.recover_incomplete_restore()
    assert recovered == (["g1"], [])
    assert service.detect_incomplete_restore() is None
