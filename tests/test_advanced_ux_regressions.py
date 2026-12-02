"""Comprehensive regression tests for v3 Advanced UX, ToastManager, Context Menus, Preview, Diagnostics, Settings & Help."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from preferences import AppPreferences, PreferencesStore
from studio.core.sourcedock_launch import LaunchResult, LaunchStatus
from studio.desktop_preview.preview_service import DesktopEnvironmentPreview, DesktopItem
from studio.help.catalog import HELP_TOPICS, get_help_topic
from studio.storage_health.deep_diagnostics import run_deep_diagnostic, supported_diagnostic_options
from studio.storage_health.models import HealthSnapshot, HealthStatus, PhysicalDevice
from studio.ui.presentation import (
    ContextActionMenu,
    ToastManager,
    bind_row_context_menu,
    format_integer,
)
from ui import IconSettingsWindow


def _pump() -> None:
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def test_toast_manager_lifecycle_dedupe_and_critical_persistence() -> None:
    tm = ToastManager(max_visible=2, language="tr")
    tid1 = tm.notify("İlk bilgi", severity="info", timeout_ms=5000, dedupe_key="sd")
    assert tid1 is not None
    assert tm.active_count() == 1

    # Same dedupe_key replaces existing toast rather than stacking
    tid2 = tm.notify("Güncel bilgi", severity="success", timeout_ms=3000, dedupe_key="sd")
    assert tid2 != tid1
    assert tm.active_count() == 1

    # Critical toast is persistent (timer_id is None) and survives eviction of non-critical toasts
    crit_id = tm.notify("Kritik disk uyarısı", severity="critical", persistent=True)
    assert crit_id is not None
    assert tm._entries[-1].timer_id is None
    tm.notify("Ek bilgi 1", severity="info")
    tm.notify("Ek bilgi 2", severity="info")
    assert tm.active_count() == 2
    assert any(e.toast_id == crit_id for e in tm._entries)

    assert tm.dismiss(crit_id) is True
    assert tm.dismiss(crit_id) is False
    tm.cleanup()
    assert tm.active_count() == 0


def test_sourcedock_toast_routing_and_auto_dismiss() -> None:
    win = IconSettingsWindow(backend=None, preferences_store=PreferencesStore(), initial_page="overview")
    try:
        win.request_sourcedock("open")
        assert not win.sourcedock_feedback.get_visible()
        assert win.toast_manager.active_count() == 1

        win._finish_sourcedock_request(
            win._sourcedock_request_id,
            "open",
            LaunchResult(LaunchStatus.PROCESS_STARTED, "started"),
            None,
        )
        assert win.toast_manager.active_count() == 1
        assert win.toast_manager._entries[0].timer_id is not None
        assert any(
            phrase in win.toast_manager._entries[0].label.get_text()
            for phrase in ("doğrulanamadı", "could not be verified")
        )
    finally:
        win.destroy()
        _pump()


def test_context_action_menu_empty_space_and_row_binding() -> None:
    lb = Gtk.ListBox()
    r1 = Gtk.ListBoxRow()
    r1.add(Gtk.Label(label="Row 1"))
    lb.add(r1)
    lb.show_all()

    menu = ContextActionMenu(lb)
    triggered = []
    bind_row_context_menu(
        lb,
        menu,
        lambda row: [("Test Action", lambda: triggered.append(row), True, False, "emblem-ok-symbolic")],
    )
    # Right click on empty area (y=9999) must NOT select or open menu
    ev_empty = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    ev_empty.button = 3
    ev_empty.x = 10
    ev_empty.y = 9999
    lb.emit("button-press-event", ev_empty)
    assert not menu.popover.get_visible()

    # Right click / keyboard Shift+F10 on selected row opens menu
    lb.select_row(r1)
    ev_key = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    ev_key.keyval = Gdk.KEY_F10
    ev_key.state = Gdk.ModifierType.SHIFT_MASK
    lb.emit("key-press-event", ev_key)
    assert len(menu._items_data) == 1
    menu.popdown()


def test_desktop_preview_fallback_and_portal_unavailable(tmp_path: Path) -> None:
    from studio.ui.pages.icon_settings_page import IconSettingsPageController

    class _FakeWin:
        preferences = AppPreferences(language="tr", theme="light", scale="100")
        backend = None
        on_slider_changed = lambda *_a: None
        on_reset = lambda *_a: None
        on_apply = lambda *_a: None

    ctx = DesktopEnvironmentPreview(
        wallpaper_path=None,
        desktop_items=(DesktopItem("Belgeler", "folder", is_dir=True),),
        monitors=({"index": 0, "name": "eDP-1", "width": 1920, "height": 1080, "scale_factor": 1},),
        screenshot_portal_available=False,
        screencast_portal_available=False,
    )
    with patch("studio.ui.pages.icon_settings_page.collect_desktop_preview_context", return_value=ctx):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        ctrl = IconSettingsPageController(_FakeWin(), box)
        assert ctrl.capture_btn.get_sensitive() is False
        assert "1 öğe" in ctrl.preview_caption.get_text()


def test_disk_deep_diagnostics_deltas_and_locale_integer_format() -> None:
    assert format_integer(1142, "tr") == "1.142"
    assert format_integer(1142, "en") == "1,142"

    dev = PhysicalDevice(
        identity="nvme-test",
        name="nvme0n1",
        path="/dev/nvme0n1",
        model="WD Blue SN580",
        serial="MASKED",
        firmware="1.0",
        kind="nvme",
        transport="nvme",
        size_bytes=1000**4,
        removable=False,
        system_disk=True,
        persistent_identity=True,
    )
    prev_snap = HealthSnapshot(
        identity="nvme-test",
        measured_at="2026-12-01T00:00:00+00:00",
        status=HealthStatus.HEALTHY,
        metrics={"media_errors": 0, "temperature_c": 36},
        self_test_options={"short": 2, "extended": 15},
    )
    cur_snap = HealthSnapshot(
        identity="nvme-test",
        measured_at="2026-12-02T00:00:00+00:00",
        status=HealthStatus.CRITICAL,
        metrics={"media_errors": 3, "temperature_c": 42},
        warnings=("critical_warning",),
        self_test_options={"short": 2, "extended": 15},
    )

    class _FakeSvc:
        def inspect(self, _d):
            return cur_snap

        def inspect_authorized(self, _d):
            return cur_snap

    opts = supported_diagnostic_options(dev, cur_snap)
    assert any(o["id"] == "short" and o["supported"] and o["backup_warning"] for o in opts)

    report = run_deep_diagnostic(_FakeSvc(), dev, previous=prev_snap)
    assert report.new_error_deltas == {"media_errors": 3}
    assert report.critical_backup_warning is True
    assert report.recommendations


def test_preferences_migration_settings_and_offline_help(tmp_path: Path) -> None:
    import preferences

    # Legacy settings.json with only 3 fields
    Path(preferences.CONFIG_DIR).mkdir(parents=True, exist_ok=True)
    Path(preferences.CONFIG_PATH).write_text(
        json.dumps({"language": "tr", "theme": "dark", "scale": "110"}),
        encoding="utf-8",
    )
    loaded = PreferencesStore().load()
    assert loaded.language == "tr"
    assert loaded.theme == "dark"
    assert loaded.scale == "110"
    assert loaded.notify_timeout_sec == 4
    assert loaded.disk_health_interval == 0

    # Help topics cover all 15 sections offline
    assert len(HELP_TOPICS) == 15
    assert get_help_topic("disk_health") is not None
    assert get_help_topic("troubleshooting") is not None

    win = IconSettingsWindow(backend=None, preferences_store=PreferencesStore(), initial_page="help")
    try:
        win.open_help_topic("disk_health")
        assert win._current_page_key == "help"
        assert win.help_page._selected_id == "disk_health"
        win.on_open_settings()
        assert win._current_page_key == "settings"
    finally:
        win.destroy()
        _pump()


def test_xdg_isolation_prevents_writing_to_real_home() -> None:
    assert "pytest" in os.environ.get("XDG_DATA_HOME", "")
    assert "pytest" in os.environ.get("XDG_CONFIG_HOME", "")
