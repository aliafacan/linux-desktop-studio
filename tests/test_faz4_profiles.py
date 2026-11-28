from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import zipfile
import pytest

import layout_store
import preferences
from applications import ApplicationSnapshot, UnifiedApplication
from studio.desktop.watcher_lock import WatcherPauseController
from studio.profiles.archive import ProfileArchiveError, read_profile_archive, write_profile_archive
from studio.profiles.collector import collect_profile
from studio.profiles.compatibility import check_profile_compatibility
from studio.profiles.diff import compare_profile_with_system
from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.providers.applications import compare_applications_inventory
from studio.profiles.providers.gnome import GSettingsBackend, compare_gnome_component
from studio.profiles.providers.layouts import apply_layouts, compare_layouts
from studio.profiles.providers.shortcuts import detect_shortcut_conflicts
from studio.profiles.providers.tools import TOOL_SPECS, collect_tool_settings
from studio.profiles.restore import ConcurrentApplyError, ProfileRestoreService
from studio.profiles.rollback import RollbackStore
from studio.profiles.schema import ProfileSchemaError, check_json_bounds, strip_sensitive_fields
from studio.profiles.store import ProfileStore


class _MockGSettings(GSettingsBackend):
    def __init__(self, data=None, fail_write_keys=None):
        self.data = data or {}
        self.fail_write_keys = fail_write_keys or set()

    def read_key(self, schema_id, key, path=None):
        item = self.data.get((schema_id, key, path))
        if item is None:
            return False, "", None
        return True, item[0], item[1]

    def check_key_compatibility(self, schema_id, key, expected_type, value, path=None):
        item = self.data.get((schema_id, key, path))
        if item is None:
            return "missing_dependency", f"Missing {schema_id}.{key}"
        if expected_type and item[0] != expected_type:
            return "incompatible", "GVariant type mismatch"
        return "ok", ""

    def write_key(self, schema_id, key, type_str, value, path=None):
        if (schema_id, key) in self.fail_write_keys:
            raise RuntimeError("Simulated write error")
        self.data[(schema_id, key, path)] = (type_str, value)


def _sample_bundle(pid="test-prof", schema_ver=1, components=None) -> ProfileBundle:
    comps = components or {"gnome/appearance.json": {"schema": 1, "entries": []}}
    manifest = ProfileManifest(
        profile_id=pid,
        name="Test Profile",
        description="Desc",
        icon="folder-saved-search-symbolic",
        created_at="2026-11-29 01:00:00",
        updated_at="2026-11-29 01:00:00",
        schema_version=schema_ver,
        app_version="2.1.0",
        source_distro="zorin",
        desktop_env="Zorin:GNOME",
        gnome_version="46.0",
        selected_components=tuple(sorted(comps.keys())),
        component_schemas={k: 1 for k in comps},
    )
    return ProfileBundle(manifest=manifest, components=comps)


def test_profile_archive_roundtrip_and_store_crud(tmp_path):
    store = ProfileStore(tmp_path / "profiles")
    bundle = _sample_bundle()
    store.save_profile(bundle)
    assert len(store.list_profiles()) == 1

    renamed = store.rename_profile("test-prof", "Renamed")
    assert renamed.manifest.name == "Renamed"

    dup = store.duplicate_profile("test-prof", "Copied")
    assert dup.manifest.profile_id != "test-prof"
    assert len(store.list_profiles()) == 2

    # Passive import does not touch settings
    exported = tmp_path / "out.zdsprofile"
    store.export_profile_file("test-prof", exported)
    imported = store.import_profile_file(exported)
    assert imported.manifest.profile_id.startswith("test-prof")

    store.delete_profile("test-prof")
    assert not (tmp_path / "profiles" / "test-prof.zdsprofile").exists()


def test_malicious_archives_and_checksum_and_schema_rejected(tmp_path):
    # Path traversal
    bad_zip = tmp_path / "bad.zdsprofile"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.txt", "x")
    with pytest.raises(ProfileArchiveError):
        read_profile_archive(bad_zip)

    # Duplicate member
    dup_zip = tmp_path / "dup.zdsprofile"
    with zipfile.ZipFile(dup_zip, "w") as zf:
        zf.writestr("manifest.json", "{}")
        zf.writestr("manifest.json", "{}")
    with pytest.raises(ProfileArchiveError):
        read_profile_archive(dup_zip)

    # Symlink member
    sym_zip = tmp_path / "sym.zdsprofile"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        zi = zipfile.ZipInfo("manifest.json")
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")
    with pytest.raises(ProfileArchiveError):
        read_profile_archive(sym_zip)

    # Checksum mismatch
    good = tmp_path / "good.zdsprofile"
    write_profile_archive(_sample_bundle(), good)
    tampered = tmp_path / "tampered.zdsprofile"
    with zipfile.ZipFile(good, "r") as zin, zipfile.ZipFile(tampered, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "gnome/appearance.json":
                data = b'{"schema": 1, "entries": [{"x": 1}]}\n'
            zout.writestr(info.filename, data)
    with pytest.raises(ProfileArchiveError):
        read_profile_archive(tampered)

    # Schema mismatch
    bad_schema = _sample_bundle(schema_ver=99)
    compat = check_profile_compatibility(bad_schema)
    assert compat.compatible is False

    # Excessive JSON depth
    deep: dict = {}
    cur = deep
    for _ in range(20):
        cur["a"] = {}
        cur = cur["a"]
    with pytest.raises(ProfileSchemaError):
        check_json_bounds(deep)


def test_selective_collection_and_sensitive_exclusion(tmp_path, monkeypatch):
    gs = _MockGSettings({("org.gnome.desktop.interface", "color-scheme", None): ("s", "prefer-dark")})
    bundle = collect_profile(
        name="OnlyAppearance",
        selected_categories={"gnome_appearance"},
        gsettings_backend=gs,
    )
    assert list(bundle.components.keys()) == ["gnome/appearance.json"]

    # Sensitive fields stripped
    stripped = strip_sensitive_fields({"theme": "dark", "password": "123", "wifi_psk": "abc", "nested": {"token": "t"}})
    assert stripped == {"theme": "dark", "nested": {}}

    # Verified tool config filtering
    cfg = tmp_path / "zclone_settings.json"
    cfg.write_text(json.dumps({"theme": "dark", "api_token": "secret", "unknown_key": 1}), encoding="utf-8")
    monkeypatch.setitem(TOOL_SPECS["tools/zclone.json"], "path_fn", lambda: cfg)
    collected = collect_tool_settings("tools/zclone.json")
    assert collected is not None
    assert collected["settings"] == {"theme": "dark"}


def test_gnome_missing_schema_gvariant_mismatch_and_shortcut_conflicts():
    gs = _MockGSettings({("org.gnome.desktop.interface", "cursor-size", None): ("i", 24)})
    payload = {
        "entries": [
            {"schema": "org.gnome.missing", "key": "k", "type": "s", "value": "v"},
            {"schema": "org.gnome.desktop.interface", "key": "cursor-size", "type": "s", "value": "wrong"},
        ]
    }
    diffs = compare_gnome_component("gnome/appearance.json", payload, gs)
    assert [d.status for d in diffs] == ["missing_dependency", "incompatible"]

    conflicts = detect_shortcut_conflicts(
        {
            "bindings": [{"schema": "wm", "key": "close", "value": ["<Alt>F4"]}],
            "custom": [{"name": "Kill", "binding": "<Alt>F4", "command": "xkill"}],
        }
    )
    assert len(conflicts) == 1


def test_layout_conflict_and_desktop_traversal_and_cross_distro_apps(tmp_path, monkeypatch):
    monkeypatch.setattr(layout_store, "LAYOUTS_PATH", tmp_path / "layouts.json")
    monkeypatch.setattr("desktop_layouts.DesktopLayoutService._detect_host_bridge", lambda self: False)
    monkeypatch.setattr("desktop_layouts.DesktopLayoutService._detect_desktop_dir", lambda self: tmp_path)

    # Path traversal in launcher filename rejected
    diffs = compare_layouts(
        {"records": []},
        {"launchers": [{"file_name": "../../evil.desktop", "exec_command": "/bin/true"}]},
    )
    assert diffs[0].status == "incompatible"

    # Layout conflict rename mode preserves existing
    ls = layout_store.LayoutStore()
    ls.save_layout("Work", {"a": "1,2"})
    s, f, _ = apply_layouts(
        {"records": [{"key": "work", "name": "Work", "layout": {"b": "3,4"}}]},
        {"launchers": []},
        {"layout:work"},
        conflict_mode="rename",
    )
    assert len(s) == 1 and not f
    assert len(ls.load_all()) == 2

    # Cross-distro APT not assumed compatible
    class _FakeInv:
        def load_snapshot(self):
            return ApplicationSnapshot(applications=[])

    app_diffs = compare_applications_inventory(
        {"distro": "ubuntu", "native_manager": "apt", "applications": [{"name": "Vim", "source": "apt", "package": "vim", "version": "9.0"}]},
        service=_FakeInv(),
    )
    assert app_diffs[0].status in {"incompatible", "missing_dependency"}


def test_partial_restore_rollback_and_concurrent_apply_and_watcher_pause(tmp_path):
    gs = _MockGSettings(
        {
            ("org.gnome.desktop.interface", "color-scheme", None): ("s", "default"),
            ("org.gnome.desktop.interface", "cursor-size", None): ("i", 24),
        },
        fail_write_keys={("org.gnome.desktop.interface", "cursor-size")},
    )
    bundle = _sample_bundle(
        components={
            "gnome/appearance.json": {
                "schema": 1,
                "entries": [
                    {"schema": "org.gnome.desktop.interface", "key": "color-scheme", "type": "s", "value": "prefer-dark"},
                    {"schema": "org.gnome.desktop.interface", "key": "cursor-size", "type": "i", "value": 48},
                ],
            }
        }
    )
    rb_store = RollbackStore(tmp_path / "rollbacks")
    pause_ctrl = WatcherPauseController(tmp_path / "watcher.pause")
    svc = ProfileRestoreService(
        rollback_store=rb_store,
        pause_controller=pause_ctrl,
        gsettings_backend=gs,
        apply_lock_path=tmp_path / "apply.lock",
    )

    report = svc.apply_profile(
        bundle,
        {"org.gnome.desktop.interface.color-scheme", "org.gnome.desktop.interface.cursor-size"},
    )
    assert "org.gnome.desktop.interface.color-scheme" in report.succeeded
    assert "org.gnome.desktop.interface.cursor-size" in report.failed
    assert "org.gnome.desktop.interface.color-scheme" in report.rolled_back
    assert gs.data[("org.gnome.desktop.interface", "color-scheme", None)][1] == "default"
    assert pause_ctrl.is_paused() is False

    # Concurrent apply blocked
    assert svc._apply_lock.acquire() is True
    try:
        with pytest.raises(ConcurrentApplyError):
            svc.apply_profile(bundle, set())
    finally:
        svc._apply_lock.release()


def test_gtk_profiles_page_smoke(tmp_path, monkeypatch):
    if not os.environ.get("DISPLAY"):
        pytest.skip("DISPLAY not available")
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    from desktop_entries import DesktopEntryStore
    from desktop_layouts import DesktopLayoutService
    from ui import IconSettingsWindow

    cfg_dir = tmp_path / "cfg"
    monkeypatch.setattr(preferences, "CONFIG_DIR", str(cfg_dir))
    monkeypatch.setattr(preferences, "CONFIG_PATH", str(cfg_dir / "settings.json"))
    monkeypatch.setattr(DesktopEntryStore, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(DesktopLayoutService, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(DesktopLayoutService, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(IconSettingsWindow, "reload_applications_async", lambda self, force_updates=False: None)

    store = preferences.PreferencesStore()
    store.save(preferences.AppPreferences(language="tr", theme="dark", scale="100"))
    win = IconSettingsWindow(backend=None, preferences_store=store, backend_error="Demo")
    win.show_all()
    win._navigate_to("profiles")
    while Gtk.events_pending():
        Gtk.main_iteration()
    assert win._current_page_key == "profiles"
    win.desktop_watcher.stop()
    win.startup_page.stop_monitor()
    win.destroy()
