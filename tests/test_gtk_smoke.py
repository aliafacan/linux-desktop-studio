from __future__ import annotations

import os
import pytest

import preferences
from preferences import AppPreferences, PreferencesStore
from studio.ui.navigation import DESTINATIONS, PAGE_ORDER, resolve_destination
from studio.core.integration import normalize_page_name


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
    from studio.permissions.models import FlatpakAppEntry, FlatpakPermissionsSnapshot
    from studio.ui.pages import permissions_page

    monkeypatch.setattr(DesktopEntryStore, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(DesktopLayoutService, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(DesktopLayoutService, "_detect_desktop_dir", lambda self: tmp_path)
    monkeypatch.setattr(IconSettingsWindow, "reload_applications_async", lambda self, force_updates=False: None)
    app_id = "org.example.App"
    monkeypatch.setattr(permissions_page, "list_flatpak_apps", lambda: [FlatpakAppEntry(app_id, "Example", "user")])
    monkeypatch.setattr(
        permissions_page, "get_app_permissions",
        lambda key: FlatpakPermissionsSnapshot(key, (), (), (), {}, False),
    )

    store = PreferencesStore()
    store.save(AppPreferences(language="tr", theme="light", scale="100"))

    win = IconSettingsWindow(backend=None, preferences_store=store, backend_error="No extension")
    win.show_all()
    while Gtk.events_pending():
        Gtk.main_iteration()

    assert win.backend is None
    assert win.reset_btn.get_sensitive() is False
    assert win.apply_btn.get_sensitive() is False

    # Every legacy page opens and highlights its grouped sidebar destination.
    for key in PAGE_ORDER:
        win._navigate_to(key)
        assert win._current_page_key == key
        destination = resolve_destination(key)
        assert destination is not None
        assert win.pages.get_visible_child_name() == destination.key
        assert win._page_scrollers[key].get_mapped()
        if destination.key in win._nav_buttons:
            assert win._nav_buttons[destination.key].get_active()

    for cli_name, page_key in {
        "icons": "icon_settings",
        "system-information": "system_information",
        "desktop-settings": "desktop_settings",
    }.items():
        normalized = normalize_page_name(cli_name)
        win._navigate_to(normalized)
        assert win._current_page_key == page_key
        assert win.pages.get_visible_child_name() == resolve_destination(page_key).key

    for destination_key, tabs in win._destination_tabs.items():
        item = next(item for item in DESTINATIONS if item.key == destination_key)
        win._navigate_to(item.pages[0])
        for index, page_key in enumerate(item.pages):
            tabs.set_current_page(index)
            assert win._current_page_key == page_key
            assert win._nav_buttons[destination_key].get_active()

    win._navigate_to("history")
    win.history_page.search_entry.set_text("demo")
    win.history_page._on_search_changed(win.history_page.search_entry)
    win.history_page.category_filter = "services"
    win.history_page.cat_combo.set_active_id("services")
    win._navigate_to("launchers")
    win.shortcuts_page.display_name_entry.set_text("Draft launcher")
    win.shortcuts_page._set_dirty(True)
    win.preferences.language = "en"
    win._refresh_texts()
    assert win.history_page.search_text == "demo"
    assert win.history_page.category_filter == "services"
    assert win.shortcuts_page.display_name_entry.get_text() == "Draft launcher"

    deep_link = IconSettingsWindow(
        backend=None,
        preferences_store=store,
        backend_error="No extension",
        initial_page="permissions",
        initial_app_id=app_id,
    )
    assert deep_link._current_page_key == "permissions"
    assert deep_link.permissions_page.pending_app_id == app_id
    deep_link.show_all()
    from gi.repository import GLib
    from time import monotonic, sleep

    deadline = monotonic() + 2
    while deep_link.permissions_page.selected_snapshot is None and monotonic() < deadline:
        GLib.MainContext.default().iteration(False)
        sleep(0.01)
    assert deep_link._page_scrollers["permissions"].get_mapped()
    assert deep_link.permissions_page.selected_snapshot.app_id == app_id
    deep_link.desktop_watcher.stop()
    deep_link.destroy()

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
    win._nav_buttons["overview"].grab_focus()
    assert win.get_focus() is win._nav_buttons["overview"]
    assert win.get_focus().get_accessible().get_name() == "Overview"

    # Verify dark theme + 125% scale
    win.preferences.theme = "dark"
    win.preferences.scale = "125"
    win._apply_theme()
    win._refresh_texts()

    win.desktop_watcher.stop()
    win.destroy()
