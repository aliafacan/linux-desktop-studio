"""Faz 6.4 regression tests for Icon Settings, Desktop Shortcuts, Desktop Layouts, and badge/fixture fixes."""

from __future__ import annotations

from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from desktop_entries import DesktopEntryInfo as DesktopEntry
from layout_store import LayoutRecord
from studio.ui.components import status_badge
from studio.ui.pages.diagnostics_page import DiagnosticsPageController
from studio.ui.pages.icon_settings_page import IconSettingsPageController
from studio.ui.pages.layouts_page import LayoutsPageController, parse_layout_coordinates
from studio.ui.pages.shortcuts_page import ShortcutsPageController


def _dummy_window(*, lang: str = "tr", backend=None, width: int = 1366):
    saved_entries: list[dict] = []
    entry1 = DesktopEntry(
        path="/tmp/Desktop/firefox.desktop",
        file_name="firefox.desktop",
        display_name="Firefox",
        icon="web-browser",
        exec_command="/usr/bin/firefox",
        comment="Web browser",
    )
    entry2 = DesktopEntry(
        path="/tmp/Desktop/notes.desktop",
        file_name="notes.desktop",
        display_name="Notes",
        icon="accessories-text-editor",
        exec_command="/usr/bin/notes",
        comment="Quick notes",
    )

    def _save_entry(**kwargs):
        saved_entries.append(kwargs)
        return DesktopEntry(
            path=kwargs["original_path"],
            file_name=kwargs["file_name"],
            display_name=kwargs["display_name"],
            icon=kwargs["icon"],
            exec_command=kwargs["exec_command"],
            comment=kwargs["comment"],
        )

    rec1 = LayoutRecord(
        key="work",
        name="Çalışma Düzeni",
        saved_at="2026-11-29 10:00",
        item_count=2,
        layout={"firefox.desktop": "100,120", "notes.desktop": "320,120"},
    )
    rec2 = LayoutRecord(
        key="clean",
        name="Sade Düzen",
        saved_at="2026-11-28 18:00",
        item_count=1,
        layout={"firefox.desktop": "80,80"},
    )

    return SimpleNamespace(
        preferences=SimpleNamespace(language=lang, theme="light", scale="100", startup_layout_key="work"),
        backend=backend,
        selected_desktop_path=None,
        selected_layout_key=None,
        desktop_item_count=0,
        desktop_store=SimpleNamespace(list_entries=lambda: [entry1, entry2], save_entry=_save_entry, _saved=saved_entries),
        layout_store=SimpleNamespace(load_all=lambda: [rec1, rec2]),
        startup_page=SimpleNamespace(entries=[]),
        services_page=SimpleNamespace(user_units=[]),
        applications=[],
        get_size=lambda: (width, 768),
        on_slider_changed=lambda *_a: None,
        on_reset=lambda *_a: None,
        on_apply=lambda *_a: None,
        on_save_layout=lambda *_a: None,
        on_restore_layout=lambda *_a: None,
        on_toggle_autoload_layout=lambda *_a: None,
        on_rename_layout=lambda *_a: None,
        on_delete_layout=lambda *_a: None,
        _startup_summary_text=lambda: "Başlangıç: Çalışma Düzeni",
    )


def test_semantic_status_badge_classes() -> None:
    b_danger = status_badge("Başarısız", role="danger")
    b_err = status_badge("Hata", role="error")
    b_neut = status_badge("Devre Dışı", role="neutral")
    b_muted = status_badge("Bilinmiyor", role="muted")
    b_ok = status_badge("Etkin", role="success")
    assert b_danger.get_style_context().has_class("kit-badge-error")
    assert b_err.get_style_context().has_class("kit-badge-error")
    assert b_neut.get_style_context().has_class("kit-badge-neutral")
    assert b_muted.get_style_context().has_class("kit-badge-neutral")
    assert b_ok.get_style_context().has_class("kit-badge-success")


def test_icon_settings_page_mock_backend_and_spin_sync() -> None:
    backend = SimpleNamespace(commit_called=False)
    win = _dummy_window(backend=backend)
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = IconSettingsPageController(win, container)
    container.show_all()

    assert win.size_slider.get_sensitive()
    assert ctrl.size_spin.get_sensitive()
    assert win.reset_btn.get_style_context().has_class("kit-secondary-action")
    assert not win.reset_btn.get_style_context().has_class("destructive-action")
    win.size_slider.set_value(64)
    assert int(ctrl.size_spin.get_value()) == 64
    ctrl.width_spin.set_value(120)
    assert int(win.width_slider.get_value()) == 120

    # Without backend -> hidden & insensitive
    win_none = _dummy_window(backend=None)
    c_none = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    IconSettingsPageController(win_none, c_none)
    assert not win_none.reset_btn.get_sensitive()
    assert not win_none.apply_btn.get_sensitive()
    assert not win_none.icon_controls_box.get_visible()


def test_shortcuts_page_master_detail_dirty_and_narrow_back() -> None:
    win = _dummy_window(width=1366)
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = ShortcutsPageController(win, container)
    container.show_all()
    ctrl.reload()

    assert ctrl.list_stack.get_visible_child_name() == "list"
    assert ctrl.right_stack.get_visible_child_name() == "detail"
    assert ctrl.display_name_entry.get_text() == "Firefox"
    assert not ctrl._dirty

    ctrl.display_name_entry.set_text("Firefox Nightly")
    assert ctrl._dirty
    assert ctrl.dirty_badge.get_visible()

    ctrl.discard_btn.clicked()
    assert not ctrl._dirty
    assert ctrl.display_name_entry.get_text() == "Firefox"

    ctrl.display_name_entry.set_text("Firefox Custom")
    ctrl.save_btn.clicked()
    assert len(win.desktop_store._saved) == 1
    assert win.desktop_store._saved[0]["display_name"] == "Firefox Custom"

    # Narrow mode: shows list first, selecting a row opens detail with back_btn, back returns to list
    win.get_size = lambda: (800, 600)
    ctrl.sync_responsive_mode()
    assert ctrl.left_pane.get_visible()
    assert not ctrl.right_stack.get_visible()
    rows = ctrl.listbox.get_children()
    ctrl.listbox.select_row(rows[1])
    assert not ctrl.left_pane.get_visible()
    assert ctrl.right_stack.get_visible()
    assert ctrl.back_btn.get_visible()
    ctrl.back_btn.clicked()
    assert ctrl.left_pane.get_visible()
    assert not ctrl.right_stack.get_visible()


def test_layouts_page_coordinate_preview_and_empty_state() -> None:
    pts = parse_layout_coordinates({"a.desktop": "100,200", "b.desktop": "invalid"})
    assert pts == [("a.desktop", 100.0, 200.0)]

    win = _dummy_window(width=1366)
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = LayoutsPageController(win, container)
    container.show_all()
    ctrl.reload()

    assert ctrl.stack.get_visible_child_name() == "list"
    assert len(ctrl.listbox.get_children()) == 2
    assert ctrl.preview_card.get_visible()
    assert "2 / 2" in ctrl.preview_meta.get_text()

    win.layout_store = SimpleNamespace(load_all=lambda: [])
    ctrl.reload()
    assert ctrl.stack.get_visible_child_name() == "empty"
    assert not ctrl.preview_card.get_visible()


def test_diagnostics_fixture_mode_prevents_real_system_overwrite() -> None:
    win = _dummy_window()
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = DiagnosticsPageController(win, container)
    ctrl._fixture_mode = True
    ctrl._on_diag_loaded([])
    ctrl.reload_async()
    assert ctrl.diagnostics == []
    assert ctrl.diag_stack.get_visible_child_name() == "empty"
