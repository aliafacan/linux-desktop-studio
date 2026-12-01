"""Functional GTK3 UI tests for all new v3 page controllers (Section 18)."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import preferences
from studio.core.history import ActionHistoryStore
from studio.desktop_settings.service import DesktopSettingsService
from studio.extensions.models import ExtensionInfo
from studio.maintenance.models import CleanupCandidate, HealthCheckItem
from studio.permissions.models import FlatpakAppEntry, FlatpakPermissionsSnapshot
from studio.system_info.collector import collect_system_snapshot
from studio.ui.pages.desktop_settings_page import DesktopSettingsPageController
from studio.ui.pages.extensions_page import ExtensionsPageController
from studio.ui.pages.maintenance_page import MaintenancePageController
from studio.ui.pages.permissions_page import PermissionsPageController
from studio.ui.pages.system_information_page import SystemInformationPageController
from tests.test_desktop_settings import FakeGSettingsAdapter


def _make_win(lang: str = "tr"):
    return SimpleNamespace(
        preferences=SimpleNamespace(language=lang),
        _navigate_to=lambda _page: None,
    )


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_extensions_page_functional_flow(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("tr")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    hist = ActionHistoryStore(tmp_path / "history.json")
    ctrl = ExtensionsPageController(win, box, hist)

    exts = [
        ExtensionInfo(
            uuid="u@ext",
            name="User Ext",
            description="Desc",
            version="1",
            enabled=True,
            state="ENABLED",
            scope="user",
            path=str(tmp_path),
            has_prefs=True,
            compatible=True,
        ),
        ExtensionInfo(
            uuid="s@ext",
            name="Sys Ext",
            description="Sys",
            version="2",
            enabled=False,
            state="OUT_OF_DATE",
            scope="system",
            path=str(tmp_path),
            has_prefs=False,
            compatible=False,
        ),
    ]
    ctrl._on_loaded(exts, True)
    assert len(ctrl.installed_list.get_children()) == 2
    ctrl.search_entry.set_text("User")
    ctrl._on_search_changed(ctrl.search_entry)
    assert len(ctrl.installed_list.get_children()) == 1
    win.preferences.language = "en"
    ctrl.refresh_texts()
    ctrl.cleanup()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_system_information_page_functional_flow() -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("en")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    ctrl = SystemInformationPageController(win, box)
    snap = collect_system_snapshot()
    ctrl._on_loaded(snap)
    assert ctrl._has_loaded is True
    assert len(ctrl.content_box.get_children()) >= 5
    win.preferences.language = "tr"
    ctrl.refresh_texts()
    ctrl.cleanup()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_desktop_settings_page_functional_flow(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("tr")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    hist = ActionHistoryStore(tmp_path / "history.json")
    adapter = FakeGSettingsAdapter(
        {
            "org.gnome.desktop.interface": {"enable-animations": True, "text-scaling-factor": 1.0},
            "org.gnome.mutter": {"center-new-windows": False},
        }
    )
    svc = DesktopSettingsService(adapter=adapter)
    ctrl = DesktopSettingsPageController(win, box, hist, service=svc)
    ctrl._on_loaded(svc.list_supported_settings())
    assert len(ctrl.content_box.get_children()) == 2  # appearance + windows
    win.preferences.language = "en"
    ctrl.refresh_texts()
    ctrl.cleanup()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_permissions_and_maintenance_pages_functional_flow(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("tr")
    hist = ActionHistoryStore(tmp_path / "history.json")

    p_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    p_ctrl = PermissionsPageController(win, p_box, hist, initial_app_id="org.gnome.Calculator")
    p_ctrl._on_apps_loaded([FlatpakAppEntry("org.gnome.Calculator", "Calculator", "user", True)])
    assert len(p_ctrl.app_listbox.get_children()) == 1
    p_ctrl.selected_app = p_ctrl.apps[0]
    p_ctrl._on_permissions_loaded(
        FlatpakPermissionsSnapshot("org.gnome.Calculator", ("wayland",), (), ("host",), {}, True, ("filesystem=host",))
    )
    assert len(p_ctrl.detail_box.get_children()) >= 3
    p_ctrl.cleanup()

    m_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    m_ctrl = MaintenancePageController(win, m_box, hist)
    m_ctrl._on_loaded(
        [HealthCheckItem("disk_root", "ok", "Root usage 40%")],
        [CleanupCandidate("studio_cache", "Zorin Desktop Studio", "Cache", (), 0, 0, "low")],
    )
    assert len(m_ctrl.content_box.get_children()) == 2
    m_ctrl.cleanup()
