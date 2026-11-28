from __future__ import annotations

import os
import pytest

import preferences
from preferences import AppPreferences, PreferencesStore
from studio.ui.navigation import PAGE_ORDER


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available for GTK smoke test")
def test_gtk_window_smoke_without_icon_backend(tmp_path, monkeypatch):
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    cfg_dir = tmp_path / "zorin-icon-settings"
    monkeypatch.setattr(preferences, "CONFIG_DIR", str(cfg_dir))
    monkeypatch.setattr(preferences, "CONFIG_PATH", str(cfg_dir / "settings.json"))

    from ui import IconSettingsWindow
    from desktop_entries import DesktopEntryStore
    from desktop_layouts import DesktopLayoutService
    from applications import ApplicationSnapshot

    monkeypatch.setattr(DesktopEntryStore, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(DesktopLayoutService, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(DesktopLayoutService, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(IconSettingsWindow, "reload_applications_async", lambda self, force_updates=False: None)

    store = PreferencesStore()
    store.save(AppPreferences(language="tr", theme="light", scale="100"))

    win = IconSettingsWindow(backend=None, preferences_store=store, backend_error="No extension")
    win.show_all()
    while Gtk.events_pending():
        Gtk.main_iteration()

    assert win.backend is None
    assert win.reset_btn.get_sensitive() is False
    assert win.apply_btn.get_sensitive() is False

    # Verify all 11 pages can be navigated cleanly
    for key in PAGE_ORDER:
        win._navigate_to(key)
        assert win._current_page_key == key

    # Verify narrow window (800x600) triggers compact sidebar and wider (1366x768) expands
    from gi.repository import Gdk

    rect_narrow = Gdk.Rectangle()
    rect_narrow.width = 800
    rect_narrow.height = 600
    win._on_shell_size_allocate(win, rect_narrow)
    assert win._compact_sidebar is True

    rect_wide = Gdk.Rectangle()
    rect_wide.width = 1366
    rect_wide.height = 768
    win._on_shell_size_allocate(win, rect_wide)
    assert win._compact_sidebar is False

    for w, h in ((800, 600), (1024, 768), (1366, 768)):
        win.resize(w, h)
        while Gtk.events_pending():
            Gtk.main_iteration()

    # Verify accessibility labels on footer settings & sidebar toggle buttons
    assert bool(win.footer_settings_btn.get_tooltip_text())
    assert bool(win.sidebar_toggle.get_tooltip_text())

    # Verify dark theme + 125% scale
    win.preferences.theme = "dark"
    win.preferences.scale = "125"
    win._apply_theme()
    win._refresh_texts()

    win.desktop_watcher.stop()
    win.destroy()
