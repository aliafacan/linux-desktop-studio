"""Functional GTK3 UI behavior tests for all new v3 page controllers (Section 5)."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio.core.history import ActionHistoryStore
from studio.desktop_settings.service import DesktopSettingsService
from studio.extensions.models import ExtensionInfo
from studio.maintenance.models import CleanupCandidate, HealthCheckItem
from studio.permissions.models import FlatpakAppEntry, FlatpakPermissionsSnapshot
from studio.system_info.collector import collect_system_snapshot
from studio.system_info.exporter import export_system_report
from studio.ui.pages.desktop_settings_page import DesktopSettingsPageController
from studio.ui.pages.extensions_page import ExtensionsPageController
from studio.ui.pages.maintenance_page import MaintenancePageController
from studio.ui.pages.permissions_page import PermissionsPageController
from studio.ui.pages.profiles_page import ProfilesPageController
from studio.ui.pages.system_information_page import SystemInformationPageController
from tests.test_desktop_settings import FakeGSettingsAdapter


def _make_win(lang: str = "tr"):
    return SimpleNamespace(
        preferences=SimpleNamespace(language=lang),
        _navigate_to=lambda _page: None,
    )


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_extensions_page_actions_enable_disable_uninstall_and_error(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("tr")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    hist = ActionHistoryStore(tmp_path / "history.json")
    ctrl = ExtensionsPageController(win, box, hist)

    calls: list[tuple[str, str]] = []
    monkeypatch.setattr("studio.ui.pages.extensions_page.enable_extension", lambda u: (calls.append(("enable", u)) or True, "ok"))
    monkeypatch.setattr("studio.ui.pages.extensions_page.disable_extension", lambda u: (calls.append(("disable", u)) or True, "ok"))
    monkeypatch.setattr("studio.ui.pages.extensions_page.uninstall_user_extension", lambda u: (calls.append(("uninstall", u)) or True, "removed"))

    ext = ExtensionInfo("u@ext", "User Ext", "Desc", "1", False, "DISABLED", "user", str(tmp_path), True, compatible=True)
    ctrl._on_loaded([ext], True)
    ctrl._on_switch_toggled(Gtk.Switch(), True, "u@ext")
    ctrl._on_switch_toggled(Gtk.Switch(), False, "u@ext")
    assert calls == [("enable", "u@ext"), ("disable", "u@ext")]

    # Uninstall cancel vs confirm via MessageDialog mock
    class _FakeDialog:
        next_resp = Gtk.ResponseType.CANCEL

        def __init__(self, **_kw):
            pass

        def format_secondary_text(self, _txt: str):
            pass

        def run(self):
            return self.next_resp

        def destroy(self):
            pass

    monkeypatch.setattr(Gtk, "MessageDialog", _FakeDialog)
    ctrl._on_uninstall_clicked(ext)
    assert len(calls) == 2  # Cancelled

    _FakeDialog.next_resp = Gtk.ResponseType.OK
    ctrl._on_uninstall_clicked(ext)
    assert ("uninstall", "u@ext") in calls

    # Install failure banner
    ctrl._on_install_done("u@ext", False, "network timeout")
    assert len(ctrl.banner_slot.get_children()) == 1

    ctrl.cleanup()
    assert ctrl._destroyed is True


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_desktop_settings_apply_and_revert_flow(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("en")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    hist = ActionHistoryStore(tmp_path / "history.json")
    adapter = FakeGSettingsAdapter({"org.gnome.desktop.interface": {"enable-animations": True}})
    svc = DesktopSettingsService(adapter=adapter)
    ctrl = DesktopSettingsPageController(win, box, hist, service=svc)
    items = svc.list_supported_settings()
    ctrl._on_loaded(items)

    desc = items[0][0]
    ctrl._apply(desc, False)
    assert adapter.get_value("org.gnome.desktop.interface", "enable-animations") is False
    ctrl._revert(desc)
    assert adapter.get_value("org.gnome.desktop.interface", "enable-animations") is True
    ctrl.cleanup()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_permissions_risky_confirm_cancel_and_maintenance_confirm(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("tr")
    hist = ActionHistoryStore(tmp_path / "history.json")

    p_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    p_ctrl = PermissionsPageController(win, p_box, hist, initial_app_id="org.gnome.Calculator")
    p_ctrl._on_apps_loaded([FlatpakAppEntry("org.gnome.Calculator", "Calculator", "user", True)])
    p_ctrl.selected_app = p_ctrl.apps[0]
    p_ctrl._on_permissions_loaded(FlatpakPermissionsSnapshot("org.gnome.Calculator", ("wayland",), (), ("host",), {}, True, ("filesystem=host",)))

    applied: list[tuple[str, ...]] = []
    monkeypatch.setattr("studio.ui.pages.permissions_page.apply_user_override", lambda prev: (applied.append(prev.argv) or True, "ok"))

    class _FakeDialog:
        next_resp = Gtk.ResponseType.CANCEL

        def __init__(self, **_kw):
            pass

        def add_button(self, label, response):
            return Gtk.Button(label=label)

        def set_default_response(self, response):
            assert response == Gtk.ResponseType.CANCEL

        def format_secondary_text(self, _txt: str):
            pass

        def run(self):
            return self.next_resp

        def destroy(self):
            pass

    monkeypatch.setattr(Gtk, "MessageDialog", _FakeDialog)
    p_ctrl._apply_override("org.gnome.Calculator", "filesystem", "host", True)
    assert applied == []  # Cancelled risky permission

    _FakeDialog.next_resp = Gtk.ResponseType.OK
    p_ctrl._apply_override("org.gnome.Calculator", "filesystem", "host", True)
    assert len(applied) == 1
    p_ctrl.cleanup()

    # Maintenance cleanup confirm
    target_file = tmp_path / "cache.tmp"
    target_file.write_bytes(b"abc")
    m_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    m_ctrl = MaintenancePageController(win, m_box, hist)
    cand = CleanupCandidate("studio_cache", "Zorin Desktop Studio", "Cache", (str(target_file),), 1, 3, "low")
    m_ctrl._on_loaded([HealthCheckItem("disk_root", "ok", "Root 40%")], [cand])
    _FakeDialog.next_resp = Gtk.ResponseType.CANCEL
    m_ctrl._confirm_and_clean(cand)
    assert target_file.exists()
    _FakeDialog.next_resp = Gtk.ResponseType.OK
    m_ctrl._confirm_and_clean(cand)
    assert not target_file.exists()
    m_ctrl.cleanup()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="DISPLAY not available")
def test_profiles_recovery_banner_and_system_report_anonymization(tmp_path: Path, monkeypatch) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    win = _make_win("en")
    hist = ActionHistoryStore(tmp_path / "history.json")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    ctrl = ProfilesPageController(win, box, hist)

    monkeypatch.setattr(ctrl.restore_service, "detect_incomplete_restore", lambda: {"rollback_id": "rb-1", "profile_name": "Work"})
    ctrl._refresh_recovery_banner()
    assert len(ctrl.recovery_slot.get_children()) == 2

    monkeypatch.setattr(ctrl.restore_service, "recover_incomplete_restore", lambda: (["k1"], []))
    monkeypatch.setattr(ctrl.restore_service, "detect_incomplete_restore", lambda: None)
    ctrl._on_recover_pending(Gtk.Button())
    assert len(ctrl.recovery_slot.get_children()) == 0

    snap = collect_system_snapshot()
    s_ctrl = SystemInformationPageController(win, Gtk.Box())
    s_ctrl._on_loaded(snap)
    report = export_system_report(snap, fmt="markdown", anonymize=True)
    assert "[HOST]" in report
    s_ctrl.cleanup()
