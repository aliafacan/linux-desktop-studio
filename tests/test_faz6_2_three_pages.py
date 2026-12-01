"""Faz 6.2 regression tests for Overview, Application Inventory, and Background Services pages."""

from __future__ import annotations

import os
import platform
from types import SimpleNamespace
from unittest.mock import patch

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from applications import SOURCE_APT, SOURCE_FLATPAK, UnifiedApplication
from studio.core.history import HistoryEntry
from studio.startup.systemd_user import SystemdUnitInfo
from studio.ui.pages.applications_page import ApplicationsPageController
from studio.ui.pages.overview_page import OverviewPageController
from studio.ui.pages.services_page import (
    ServicesPageController,
    localize_enablement_state,
    localize_runtime_state,
)
import studio.ui.pages.overview_page as overview_page


def _dummy_window(*, lang: str = "tr"):
    navigated: list[str] = []
    win = SimpleNamespace(
        backend=None,
        preferences=SimpleNamespace(language=lang),
        applications=[],
        applications_loading=False,
        application_provider_errors=[],
        services_page=SimpleNamespace(user_units=[], _has_loaded=False),
        startup_page=SimpleNamespace(entries=[]),
        diagnostics_page=SimpleNamespace(diagnostics=[]),
        profiles_page=SimpleNamespace(profiles=[]),
        layout_store=SimpleNamespace(load_all=lambda: []),
        history_store=SimpleNamespace(load=lambda: []),
        _navigate_to=lambda key: navigated.append(key),
        reload_applications_async=lambda: None,
        _navigated=navigated,
    )
    return win


def test_overview_page_never_shows_zero_before_load_and_navigates_on_click() -> None:
    win = _dummy_window(lang="tr")
    win.applications_loading = True
    win.history_store = SimpleNamespace(
        load=lambda: [
            HistoryEntry(
                timestamp="2026-11-29 01:00:00",
                category="services",
                action="restart",
                target="pipewire.service",
                status="ok",
                detail="restarted",
            )
        ]
    )
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = OverviewPageController(win, container)
    with patch.object(platform, "freedesktop_os_release", return_value={"PRETTY_NAME": "Test OS"}, create=True), patch("studio.ui.pages.overview_page.find_sourcedock_command", return_value=["/usr/bin/sourcedock"]):
        ctrl.refresh()

    # The overview now presents a compact summary instead of six equal cards.
    summary_texts = []
    for row in ctrl.summary_group.get_children():
        texts = []
        def walk(w):
            if isinstance(w, Gtk.Label):
                texts.append(w.get_text())
            if hasattr(w, "get_children"):
                for c in w.get_children():
                    walk(c)
        walk(row)
        summary_texts.append(texts)
    flat = [text for texts in summary_texts for text in texts]
    assert any("Oturum" in text or "Session" in text for text in flat)
    assert any("İşlemci" in text or "CPU" in text for text in flat)
    assert any("Bellek" in text or "Memory" in text for text in flat)
    assert all(text not in {"0", "0%"} for text in flat)

    ctrl.quick_actions["startup"].clicked()
    assert win._navigated == ["startup"]

    # A real failed service is shown; an empty service inventory produces no
    # failure banner (unknown data must not be reported as failed).
    win.services_page.user_units = [SimpleNamespace(active_state="failed", sub_state="failed")]
    ctrl.refresh()
    assert ctrl.attention_box.get_visible()
    win.services_page.user_units = []
    ctrl.refresh()
    assert not ctrl.attention_box.get_visible()


def test_applications_page_list_detail_and_sourcedock_callbacks() -> None:
    win = _dummy_window(lang="tr")
    app1 = UnifiedApplication(
        id="org.gnome.Calculator",
        name="Calculator",
        source=SOURCE_FLATPAK,
        version="46.1",
        package_name="org.gnome.Calculator",
        desktop_file="/usr/share/applications/org.gnome.Calculator.desktop",
        executable="/usr/bin/gnome-calculator",
        install_path="/var/lib/flatpak/app/org.gnome.Calculator",
    )
    app2 = UnifiedApplication(
        id="htop.desktop",
        name="htop",
        source=SOURCE_APT,
        version="3.3.0",
        package_name="htop",
        desktop_file="/usr/share/applications/htop.desktop",
        executable="/usr/bin/htop",
        install_path="/usr/bin/htop",
    )
    win.applications = [app1, app2]
    win.startup_page = SimpleNamespace(
        entries=[SimpleNamespace(enabled=True, filename="org.gnome.Calculator.desktop", exec_cmd="/usr/bin/gnome-calculator")]
    )

    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = ApplicationsPageController(win, container)
    container.show_all()
    ctrl.detail_card.hide()
    with patch("studio.ui.pages.applications_page.find_sourcedock_command", return_value=["/usr/bin/sourcedock"]):
        ctrl.render()
        assert ctrl.stack.get_visible_child_name() == "list"
        assert not ctrl.detail_card.get_visible()
        rows = ctrl.listbox.get_children()
        assert len(rows) == 2

        # Select first row -> detail card opens
        ctrl.listbox.select_row(rows[0])
        assert ctrl.selected_app is app1
        assert ctrl.detail_card.get_visible()
        assert "org.gnome.Calculator" in ctrl.detail_meta.get_text()

        # Verify SourceDock Popen callbacks for details, uninstall, and updates
        popen_calls: list[list[str]] = []
        with patch("studio.core.app_inventory.subprocess.Popen", side_effect=lambda cmd, **kw: popen_calls.append(cmd)):
            with patch("studio.ui.pages.applications_page.subprocess.Popen", side_effect=lambda cmd, **kw: popen_calls.append(cmd)):
                with patch("studio.core.app_inventory.find_sourcedock_command", return_value=["/usr/bin/sourcedock"]):
                    with patch("studio.ui.pages.applications_page.find_sourcedock_command", return_value=["/usr/bin/sourcedock"]):
                        ctrl.sd_details_btn.clicked()
                        ctrl.sd_remove_btn.clicked()
                        ctrl.sd_updates_btn.clicked()

        assert any("--details" in cmd and any("org.gnome.Calculator" in part for part in cmd) for cmd in popen_calls)
        assert any("--uninstall" in cmd and any("org.gnome.Calculator" in part for part in cmd) for cmd in popen_calls)
        assert any("--updates" in cmd for cmd in popen_calls)

    # Search filtering to no results -> empty state
    ctrl.search_entry.set_text("nonexistent-xyz-app")
    ctrl.search_entry.emit("search-changed")
    assert ctrl.stack.get_visible_child_name() == "state"
    assert not ctrl.detail_card.get_visible()


def test_services_page_localization_summary_selection_and_unavailable() -> None:
    assert localize_enablement_state("enabled") == ("Etkin", "success")
    assert localize_enablement_state("disabled") == ("Devre Dışı", "neutral")
    assert localize_enablement_state("static") == ("Statik", "info")
    assert localize_enablement_state("masked") == ("Maskeli", "warning")
    assert localize_runtime_state("active", "running") == ("Çalışıyor", "success")
    assert localize_runtime_state("failed", "failed") == ("Başarısız", "danger")
    assert localize_runtime_state("inactive", "dead") == ("Etkin Değil", "neutral")

    win = _dummy_window(lang="tr")
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = ServicesPageController(win, container)
    container.show_all()

    def _summary_texts(row_box: Gtk.Box) -> list[list[str]]:
        out = []
        for card in row_box.get_children():
            texts: list[str] = []
            def walk(w):
                if isinstance(w, Gtk.Label):
                    texts.append(w.get_text())
                if hasattr(w, "get_children"):
                    for c in w.get_children():
                        walk(c)
            walk(card)
            out.append(texts)
        return out

    # Before loading, summary cards show "—" and detail card is hidden
    initial_summary = _summary_texts(ctrl.summary_row)
    assert all("—" in t for t in initial_summary)
    assert not ctrl.detail_card.get_visible()

    u_running = SystemdUnitInfo(
        name="syncthing.service",
        scope="user",
        unit_type="service",
        load_state="loaded",
        active_state="active",
        sub_state="running",
        unit_file_state="enabled",
        description="Syncthing user daemon",
        main_pid=os.getpid(),
        fragment_path="/home/user/.config/systemd/user/syncthing.service",
        active_enter="2026-11-29 01:00:00",
        result="success",
    )
    u_failed = SystemdUnitInfo(
        name="broken-helper.service",
        scope="user",
        unit_type="service",
        load_state="loaded",
        active_state="failed",
        sub_state="failed",
        unit_file_state="disabled",
        description="Broken helper",
        result="exit-code",
    )
    u_protected = SystemdUnitInfo(
        name="dbus.service",
        scope="user",
        unit_type="service",
        load_state="loaded",
        active_state="active",
        sub_state="running",
        unit_file_state="static",
        description="D-Bus User Message Bus",
    )

    ctrl._on_loaded("user", [u_running, u_failed, u_protected], "")
    assert ctrl.list_stack.get_visible_child_name() == "list"
    loaded_summary = _summary_texts(ctrl.summary_row)
    assert "2" in loaded_summary[0]
    assert "1" in loaded_summary[1]
    assert "1" in loaded_summary[2]
    assert not ctrl.detail_card.get_visible()

    # Select mutable running unit -> detail card visible with Stop/Restart/Disable/Logs
    rows = ctrl.listbox.get_children()
    assert len(rows) == 3
    ctrl.listbox.select_row(rows[0])
    assert ctrl.detail_card.get_visible()
    assert ctrl.stop_btn.get_visible()
    assert not ctrl.start_btn.get_visible()
    assert ctrl.restart_btn.get_visible()
    assert ctrl.toggle_enable_btn.get_label() == "Devre Dışı Bırak"
    assert not ctrl.readonly_notice_label.get_visible()

    # Select protected unit -> read-only notice visible, mutation buttons hidden
    ctrl.listbox.select_row(rows[2])
    assert ctrl.detail_card.get_visible()
    assert ctrl.readonly_notice_label.get_visible()
    assert not ctrl.stop_btn.get_visible()
    assert not ctrl.restart_btn.get_visible()
    assert ctrl.logs_btn.get_visible()

    # Simulate systemd unavailable error state
    ctrl._on_loaded("user", [], "Systemd user bus unavailable")
    assert ctrl.list_stack.get_visible_child_name() == "unavailable"
    assert all("—" in t for t in _summary_texts(ctrl.summary_row))
