"""Regression tests for adaptive layout breakpoints, column reflow, and viewport density."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("GTK_CSD", "0")

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor"
for path in (ROOT, VENDOR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from studio.core.history import ActionHistoryStore
from studio.power.extension_manager import ExtensionStatus
from studio.power.profiles_sleep import PowerProfileStatus, SleepTimerSettings
from studio.power.readiness import (
    KernelResumeInfo,
    MemorySwapInfo,
    NvidiaPowerInfo,
    PowerCapabilities,
    PowerReadinessReport,
    SecureBootInfo,
)
from preferences import PreferencesStore
from studio.system_info.models import (
    BatteryInfo,
    CpuInfo,
    GeneralSystemInfo,
    GpuInfo,
    MemoryInfo,
    StorageMountInfo,
    SystemSnapshot,
)
from studio.ui.presentation import StudioPageHeader, content_width_tier
from ui import IconSettingsWindow


def _pump() -> None:
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def _rect(width: int, height: int = 768) -> Gdk.Rectangle:
    rect = Gdk.Rectangle()
    rect.x = 0
    rect.y = 0
    rect.width = width
    rect.height = height
    return rect


def _fake_window() -> SimpleNamespace:
    return SimpleNamespace(
        preferences=SimpleNamespace(language="tr"),
        _navigate_to=lambda _k: None,
    )


def test_content_width_tier_thresholds() -> None:
    assert content_width_tier(1200) == "wide"
    assert content_width_tier(1000) == "wide"
    assert content_width_tier(999) == "medium"
    assert content_width_tier(700) == "medium"
    assert content_width_tier(699) == "narrow"
    assert content_width_tier(480) == "narrow"


def test_header_keeps_actions_horizontal_above_640() -> None:
    b1 = Gtk.Button(label="Yenile")
    b2 = Gtk.Button(label="Sistem Raporu")
    header = StudioPageHeader("Sistem Bilgileri", "Alt baslik", actions=[b1, b2])
    header._resize_header(header, _rect(740, 80))
    assert header.get_orientation() == Gtk.Orientation.HORIZONTAL
    header._resize_header(header, _rect(600, 80))
    assert header.get_orientation() == Gtk.Orientation.VERTICAL


def test_system_info_adaptive_two_columns() -> None:
    from studio.ui.pages.system_information_page import SystemInformationPageController

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    ctrl = SystemInformationPageController(_fake_window(), box)
    snap = SystemSnapshot(
        general=GeneralSystemInfo("Zorin OS", "18.2", "6.8.0", "x86_64", "host", "zorin", "46.0", "wayland", 3600, "3.12", "3.24"),
        cpu=CpuInfo("Intel(R) Core(TM) i5-11400H", 6, 12, 3600.0, 52.0, 0.5),
        memory=MemoryInfo(32 * 1024**3, 22 * 1024**3, 10 * 1024**3, 2 * 1024**3, 8 * 1024**3, 0, []),
        gpus=[GpuInfo("NVIDIA GeForce GTX 1650", "NVIDIA", "nvidia", "550.0", 4096, 48.0, 10.0, True)],
        storage=[StorageMountInfo("/dev/nvme0n1p2", "/", "ext4", 100 * 1024**3, 40 * 1024**3, 60 * 1024**3)],
        battery=BatteryInfo(True, 95.0, "Charging", 98.0, 50.0, 49.0, True, "balanced"),
    )
    ctrl._on_loaded(snap)
    ctrl._relayout_device_grid(1050)
    assert ctrl._device_cols == 2
    ctrl._relayout_device_grid(520)
    assert ctrl._device_cols == 1
    assert not ctrl.summary_row.get_visible()


def test_power_page_adaptive_and_collapsed_advanced() -> None:
    from studio.ui.pages.power_page import PowerPageController

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    ctrl = PowerPageController(_fake_window(), box)
    report = PowerReadinessReport(
        capabilities=PowerCapabilities("yes", "no", "yes"),
        memory_swap=MemorySwapInfo(32.0, 40.0, 0.0, False, True),
        secure_boot=SecureBootInfo("disabled"),
        kernel_resume=KernelResumeInfo(True, "UUID=abc", None, ("freeze", "mem"), ("platform",), "quiet splash"),
        nvidia=NvidiaPowerInfo(False, {}),
    )
    ext = ExtensionStatus("hibernate-status@dromi", True, True, "enabled", "1", "46", True, "/tmp/ext", False)
    prof = PowerProfileStatus("power-profiles-daemon", "balanced", ("power-saver", "balanced", "performance"), None)
    sleep = SleepTimerSettings(300, "suspend", 900, "suspend", 600)
    ctrl._on_loaded(report, ext, None, prof, sleep)

    assert ctrl.advanced_expander.get_expanded() is False
    ctrl._relayout_power_cards(1050)
    assert ctrl._power_two_col_cols == 2
    assert ctrl.ext_card.get_orientation() == Gtk.Orientation.HORIZONTAL
    assert any(item[0] == "Kaldır" for item in ctrl.ext_overflow._items_data)

    ctrl._relayout_power_cards(520)
    assert ctrl._power_two_col_cols == 1
    assert ctrl.ext_card.get_orientation() == Gtk.Orientation.VERTICAL


def test_desktop_settings_two_column_reflow() -> None:
    from studio.desktop_settings.models import DesktopSettingDescriptor
    from studio.ui.pages.desktop_settings_page import DesktopSettingsPageController

    class _FakeService:
        def list_supported_settings(self):
            return [
                (DesktopSettingDescriptor("s1", "appearance", "org.gnome.desktop.interface", "clock-show-date", "bool", (), None, None), True),
                (DesktopSettingDescriptor("s2", "windows", "org.gnome.desktop.wm.preferences", "focus-mode", "enum", ("click", "sloppy"), None, None), "click"),
            ]

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    ctrl = DesktopSettingsPageController(_fake_window(), box, ActionHistoryStore(), service=_FakeService())
    ctrl._on_loaded(_FakeService().list_supported_settings())
    ctrl._on_desktop_allocate(box, _rect(1050))
    assert ctrl._cols_box.get_orientation() == Gtk.Orientation.HORIZONTAL
    assert ctrl._cols_box.get_homogeneous() is True
    ctrl._on_desktop_allocate(box, _rect(520))
    assert ctrl._cols_box.get_orientation() == Gtk.Orientation.VERTICAL
    assert ctrl._cols_box.get_homogeneous() is False


def test_management_pages_have_no_outer_scrolled_window() -> None:
    win = IconSettingsWindow(backend=None, preferences_store=PreferencesStore(), initial_page="extensions")
    try:
        for key in ("applications", "extensions", "permissions", "startup", "services", "profiles", "history", "diagnostics"):
            assert isinstance(win._page_scrollers[key], Gtk.Box)
            assert not isinstance(win._page_scrollers[key], Gtk.ScrolledWindow)
    finally:
        win.destroy()
        _pump()
