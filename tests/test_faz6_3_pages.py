"""Faz 6.3 regression tests for Startup, Diagnostics, History, and common UI fixes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from studio.core.history import HistoryEntry
from studio.startup.diagnostics import DiagnosticItem
from studio.startup.xdg_autostart import XdgAutostartEntry
from studio.ui.pages.diagnostics_page import DiagnosticsPageController, classify_diagnostic
from studio.ui.pages.history_page import HistoryPageController, format_history_detail
from studio.ui.pages.startup_page import (
    StartupPageController,
    is_blocking_issue,
    localize_autostart_issue,
)


def _dummy_window(lang: str = "tr"):
    navigated: list[str] = []
    win = SimpleNamespace(
        preferences=SimpleNamespace(language=lang, theme="light", scale="100"),
        applications=[],
        services_page=SimpleNamespace(user_units=[]),
        startup_page=SimpleNamespace(entries=[]),
        _navigate_to=lambda k: navigated.append(k),
        refresh_overview_metrics=lambda: None,
        _navigated=navigated,
        get_size=lambda: (1366, 768),
    )
    return win


def _collect_labels(widget: Gtk.Widget) -> list[str]:
    out: list[str] = []
    if isinstance(widget, Gtk.Label):
        out.append(widget.get_text())
    if hasattr(widget, "get_children"):
        for c in widget.get_children():
            out.extend(_collect_labels(c))
    return out


def test_startup_page_summary_hides_exec_and_switch_rollback(tmp_path: Path) -> None:
    win = _dummy_window("tr")
    hist = SimpleNamespace(record=lambda **_kw: None)
    e_ok = XdgAutostartEntry(
        filename="syncthing.desktop",
        path=tmp_path / "syncthing.desktop",
        name="Syncthing",
        exec_cmd="/usr/bin/syncthing serve --no-browser",
        icon="",
        comment="Dosya eşitleme",
        working_dir="",
        enabled=True,
        hidden=False,
        is_system=False,
        has_user_override=False,
        is_studio_managed=False,
        exec_valid=True,
        working_dir_valid=True,
        desktop_compatible=True,
        broken_symlink=False,
        issues=(),
    )
    e_cond = XdgAutostartEntry(
        filename="kde-helper.desktop",
        path=tmp_path / "kde-helper.desktop",
        name="KDE Helper",
        exec_cmd="/usr/bin/kde-helper",
        icon="",
        comment="",
        working_dir="",
        enabled=False,
        hidden=False,
        is_system=True,
        has_user_override=False,
        is_studio_managed=False,
        exec_valid=True,
        working_dir_valid=True,
        desktop_compatible=False,
        broken_symlink=False,
        issues=("incompatible_condition",),
    )
    e_broken = XdgAutostartEntry(
        filename="bad.desktop",
        path=tmp_path / "bad.desktop",
        name="Broken App",
        exec_cmd="/nonexistent/bin/app --secret-flag",
        icon="",
        comment="",
        working_dir="",
        enabled=True,
        hidden=False,
        is_system=False,
        has_user_override=False,
        is_studio_managed=False,
        exec_valid=False,
        working_dir_valid=True,
        desktop_compatible=True,
        broken_symlink=False,
        issues=("missing_executable",),
    )

    assert not is_blocking_issue(e_cond)
    assert is_blocking_issue(e_broken)
    assert localize_autostart_issue("missing_executable", "tr")[1] == "danger"

    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    with patch("studio.ui.pages.startup_page.user_autostart_dir", return_value=tmp_path):
        ctrl = StartupPageController(win, container, hist)
        container.show_all()
        ctrl.detail_card.hide()
        assert "—" in _collect_labels(ctrl.summary_row)
        assert not ctrl.detail_card.get_visible()

        with patch("studio.ui.pages.startup_page.list_xdg_autostart_entries", return_value=[e_ok, e_cond, e_broken]):
            with patch("studio.ui.pages.startup_page.detect_duplicate_autostart_entries", return_value=[]):
                ctrl.reload()

        rows = ctrl.listbox.get_children()
        assert len(rows) == 3
        # Full Exec command must NOT appear in main list rows
        row_text = " ".join(_collect_labels(rows[0]))
        assert "--no-browser" not in row_text

        # Selecting row keeps bottom raw panel hidden and populates metadata
        ctrl.listbox.select_row(rows[0])
        assert not ctrl.detail_card.get_visible()
        assert "/usr/bin/syncthing" in ctrl.detail_meta.get_text()

        # Switch failure reverts state and shows error banner
        sw = Gtk.Switch()
        sw.set_active(True)
        with patch("studio.ui.pages.startup_page.set_xdg_autostart_enabled", side_effect=RuntimeError("perm denied")):
            ctrl._on_switch_state_set(sw, False, e_ok)
        assert len(ctrl.banner_box.get_children()) == 1
        ctrl.stop_monitor()


def test_diagnostics_page_classification_filters_and_navigation() -> None:
    win = _dummy_window("tr")
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = DiagnosticsPageController(win, container)
    container.show_all()

    d_err = DiagnosticItem("failed_service", "backup.service", "backup.service", "Service failed", "high", "Restart")
    d_warn = DiagnosticItem("duplicate_autostart", "a.desktop, b.desktop", "Syncthing", "Duplicate", "medium", "Disable")
    d_info = DiagnosticItem("incompatible_condition", "kde.desktop", "KDE", "OnlyShowIn", "medium", "Ignore")

    assert classify_diagnostic(d_err) == ("error", "services")
    assert classify_diagnostic(d_warn) == ("warning", "startup")
    assert classify_diagnostic(d_info) == ("info", "startup")

    ctrl._on_diag_loaded([d_err, d_warn, d_info])
    assert ctrl.diag_stack.get_visible_child_name() == "list"
    assert not ctrl.diag_empty.get_visible()
    assert len(ctrl.diag_list.get_children()) == 3
    # Raw internal category codes must not leak into UI labels
    all_lbls = " ".join(_collect_labels(ctrl.diag_list))
    assert "failed_service" not in all_lbls
    assert "incompatible_condition" not in all_lbls

    ctrl.sev_buttons["error"].set_active(True)
    assert len(ctrl.diag_list.get_children()) == 1


def test_history_page_grouping_formatting_and_filters() -> None:
    assert "Başarılı: 2" in format_history_detail("ok=2, failed=1, rolled_back=0", "tr")
    assert "Succeeded: 2" in format_history_detail("ok=2, failed=1", "en")

    win = _dummy_window("tr")
    entries = [
        HistoryEntry("2026-11-29 10:00:00", "services", "restart", "pipewire.service", "ok", ""),
        HistoryEntry("2026-11-29 09:00:00", "profiles", "apply", "work-profile", "partial", "ok=2, failed=1"),
        HistoryEntry("2026-11-28 18:00:00", "autostart", "enable", "syncthing.desktop", "error", "denied"),
    ]
    store = SimpleNamespace(load=lambda: entries, clear=lambda: None)
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = HistoryPageController(win, container, store)
    container.show_all()
    ctrl.reload()

    assert ctrl.stack.get_visible_child_name() == "list"
    # 3 entries + 2 date group headers = 5 ListBoxRows
    assert len(ctrl.listbox.get_children()) == 5

    ctrl.status_buttons["error"].set_active(True)
    # 1 matching entry + 1 date header = 2 rows
    assert len(ctrl.listbox.get_children()) == 2

    ctrl.search_entry.set_text("nonexistent-target")
    ctrl.search_entry.emit("search-changed")
    assert ctrl.stack.get_visible_child_name() == "empty"
