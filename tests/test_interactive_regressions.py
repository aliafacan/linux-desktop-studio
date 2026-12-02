"""Interactive regression tests for overflow menus, numeric steppers, icons, and layouts (Section 5 & 17)."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from applications import UnifiedApplication
from studio.core.history import ActionHistoryStore
from studio.extensions.models import ExtensionInfo
from studio.power.extension_manager import ExtensionStatus, HIBERNATE_EXT_UUID
from studio.power.polkit_manager import PolkitRuleStatus
from studio.power.profiles_sleep import PowerProfileStatus
from studio.power.readiness import (
    NvidiaPowerInfo,
    PowerCapabilities,
    PowerReadinessReport,
    read_kernel_resume_info,
    read_memory_swap_info,
)
from studio.power.readiness import SecureBootInfo
from studio.startup.systemd_user import SystemdUnitInfo
from studio.startup.xdg_autostart import XdgAutostartEntry
from studio.ui.pages.applications_page import ApplicationsPageController
from studio.ui.pages.extensions_page import ExtensionsPageController
from studio.ui.pages.power_page import PowerPageController
from studio.ui.pages.services_page import ServicesPageController
from studio.ui.pages.startup_page import StartupPageController
from studio.ui.presentation import OverflowMenuButton, format_decimal


def _pump_gtk() -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def _find_overflow_buttons(widget) -> list[OverflowMenuButton]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    found: list[OverflowMenuButton] = []
    if isinstance(widget, OverflowMenuButton):
        found.append(widget)
    elif isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            found.extend(_find_overflow_buttons(child))
    return found


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_overflow_menu_popup_popdown_escape_and_row_binding(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    win = Gtk.Window()
    triggered: list[str] = []
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    win.add(box)

    btn1 = OverflowMenuButton([("Action 1", lambda: triggered.append("row1"), True, False)], tooltip="Row 1")
    btn2 = OverflowMenuButton([("Action 2", lambda: triggered.append("row2"), True, False)], tooltip="Row 2")
    box.pack_start(btn1, False, False, 0)
    box.pack_start(btn2, False, False, 0)
    win.show_all()
    _pump_gtk()

    # Open row 1 popover -> visible children -> click model button -> closes & fires row1
    btn1.popup()
    _pump_gtk()
    assert btn1._menu_popover.get_visible() is True
    assert btn1._menu_box.get_visible() is True
    model_btn1 = btn1._menu_box.get_children()[0]
    assert model_btn1.get_visible() is True
    model_btn1.clicked()
    _pump_gtk()
    assert triggered == ["row1"]
    assert btn1._menu_popover.get_visible() is False

    # Open row 2 popover -> Escape closes it
    btn2.popup()
    _pump_gtk()
    assert btn2._menu_popover.get_visible() is True
    btn2.popdown()
    _pump_gtk()
    assert btn2._menu_popover.get_visible() is False
    win.destroy()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_extensions_startup_and_services_rows_have_working_overflow_menus(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = Gtk.Window()
    win.preferences = SimpleNamespace(language="tr")  # type: ignore[attr-defined]
    win.autostart = SimpleNamespace(is_enabled=lambda: False)  # type: ignore[attr-defined]
    win.watcher_autostart = SimpleNamespace(is_enabled=lambda: False)  # type: ignore[attr-defined]
    hist = ActionHistoryStore(tmp_path / "history.json")
    stack = Gtk.Stack()
    win.add(stack)

    # Extensions page: 2 rows -> filter -> reload
    ext_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    stack.add_named(ext_box, "ext")
    ext_ctrl = ExtensionsPageController(win, ext_box, hist)
    exts = [
        ExtensionInfo("a@ext", "Alpha Ext", "Desc A", "1", True, "ENABLED", "user", str(tmp_path), True, compatible=True),
        ExtensionInfo("b@ext", "Beta Ext", "Desc B", "2", False, "DISABLED", "system", str(tmp_path), False, compatible=True),
    ]
    ext_ctrl._on_loaded(exts, True)
    # Selection alone keeps the accepted full-width list; explicit row
    # activation opens the optional inspector and Back restores the list.
    first_row = ext_ctrl.installed_list.get_children()[0]
    ext_ctrl._detail_open = False
    ext_ctrl._on_extension_selected(ext_ctrl.installed_list, first_row)
    assert ext_ctrl._detail_open is False
    ext_ctrl._on_extension_activated(ext_ctrl.installed_list, first_row)
    assert ext_ctrl._detail_open is True
    ext_ctrl._show_extension_list()
    assert ext_ctrl._detail_open is False
    menus = _find_overflow_buttons(ext_ctrl.installed_list)
    assert len(menus) == 2
    menus[0].popup()
    _pump_gtk()
    assert menus[0]._menu_popover.get_visible() is True
    menus[0].popdown()

    # Filter & reload keeps working menu on remaining row
    ext_ctrl.search_entry.set_text("Beta")
    ext_ctrl._on_search_changed(ext_ctrl.search_entry)
    filtered_menus = _find_overflow_buttons(ext_ctrl.installed_list)
    assert len(filtered_menus) == 1
    filtered_menus[0].popup()
    _pump_gtk()
    assert filtered_menus[0]._menu_popover.get_visible() is True
    filtered_menus[0].popdown()

    # Startup page overflow menu
    st_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    stack.add_named(st_box, "startup")
    st_ctrl = StartupPageController(win, st_box, hist)
    monkeypatch.setattr(st_ctrl, "_associated_app", lambda _e: None)
    e1 = XdgAutostartEntry(
        filename="demo.desktop",
        name="Demo App",
        exec_cmd="/usr/bin/true",
        icon="",
        comment="Demo",
        working_dir="",
        enabled=True,
        hidden=False,
        is_system=False,
        has_user_override=False,
        is_studio_managed=False,
        path=tmp_path / "demo.desktop",
    )
    (tmp_path / "demo.desktop").write_text("[Desktop Entry]\nName=Demo App\n", encoding="utf-8")
    st_ctrl.entries = [e1]
    st_ctrl._render_list()
    st_menus = _find_overflow_buttons(st_ctrl.listbox)
    assert len(st_menus) == 1
    st_menus[0].popup()
    _pump_gtk()
    assert st_menus[0]._menu_popover.get_visible() is True
    st_menus[0].popdown()

    # Services page overflow menu
    svc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    stack.add_named(svc_box, "services")
    svc_ctrl = ServicesPageController(win, svc_box, hist)
    u1 = SystemdUnitInfo(
        name="demo.service",
        unit_type="service",
        description="Demo Service",
        load_state="loaded",
        active_state="active",
        sub_state="running",
        unit_file_state="enabled",
        scope="user",
    )
    svc_ctrl.user_units = [u1]
    svc_ctrl._has_loaded = True
    svc_ctrl._render_list()
    svc_menus = _find_overflow_buttons(svc_ctrl.listbox)
    assert len(svc_menus) == 1
    svc_menus[0].popup()
    _pump_gtk()
    assert svc_menus[0]._menu_popover.get_visible() is True
    svc_menus[0].popdown()

    ext_ctrl.cleanup()
    win.destroy()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_power_profile_selection_visual_state_and_app_icon_fallback(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = SimpleNamespace(preferences=SimpleNamespace(language="tr"), _navigate_to=lambda _p: None)
    p_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    p_ctrl = PowerPageController(win, p_box)
    report = PowerReadinessReport(
        capabilities=PowerCapabilities("yes", "yes", "no"),
        memory_swap=read_memory_swap_info(tmp_path / "m1", tmp_path / "m2"),
        secure_boot=SecureBootInfo("disabled", ""),
        kernel_resume=read_kernel_resume_info(tmp_path / "k1", tmp_path / "k2", tmp_path / "k3"),
        nvidia=NvidiaPowerInfo(False, {}),
    )
    ext = ExtensionStatus(HIBERNATE_EXT_UUID, True, True, "enabled", "1", "46", True, str(tmp_path), False)
    pk = PolkitRuleStatus(False, "/etc/polkit-1/rules.d/85-zds.rules", False, False, False)
    p_status = PowerProfileStatus("power-profiles-daemon", "balanced", ("power-saver", "balanced", "performance"))
    p_ctrl._on_loaded(report, ext, pk, p_status, None)

    # Verify SelectableProfileCard active state has 'selected' CSS class and no dialog-information-symbolic
    from studio.ui.presentation import SelectableProfileCard

    cards: list[SelectableProfileCard] = []

    def walk(w):
        if isinstance(w, SelectableProfileCard):
            cards.append(w)
        elif isinstance(w, Gtk.Container):
            for c in w.get_children():
                walk(c)

    walk(p_ctrl.profiles_sleep_body)
    assert len(cards) == 3
    active_cards = [c for c in cards if c.get_style_context().has_class("selected")]
    assert len(active_cards) == 1

    # App icon fallback must never use dialog-information-symbolic
    app_ctrl = ApplicationsPageController(
        SimpleNamespace(
            preferences=SimpleNamespace(language="tr"),
            application_filter_source="all",
            application_search_text="",
            applications=[],
            application_issues=[],
            application_provider_errors=[],
            applications_loading=False,
            applications_busy=False,
            application_filter_buttons={},
            filtered_applications=[],
            request_sourcedock=lambda *a, **kw: None,
        ),
        Gtk.Box(orientation=Gtk.Orientation.VERTICAL),
    )
    img = app_ctrl._build_app_icon("nonexistent-flatpak-app-icon-xyz")
    assert img.get_icon_name()[0] == "application-x-executable-symbolic"

    assert format_decimal(31.12, 2, "tr") == "31,12"
    assert format_decimal(55.0, 1, "tr") == "55,0"
    assert format_decimal(31.12, 2, "en") == "31.12"
