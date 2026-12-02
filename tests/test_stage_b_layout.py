"""Regression checks for the Stage B responsive master/detail hierarchy."""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from studio.ui.pages.applications_page import ApplicationsPageController
from studio.ui.pages.permissions_page import PermissionsPageController
from tests.test_faz6_2_three_pages import _dummy_window


def test_applications_narrow_mode_uses_stack_not_vertical_paned() -> None:
    window = _dummy_window()
    window.applications = []
    window.applications_loading = False
    window.startup_page = type("Startup", (), {"entries": []})()
    host = Gtk.Box()
    controller = ApplicationsPageController(window, host)
    host.show_all()
    controller.sync_responsive_mode(600)
    assert controller.responsive.get_visible_child_name() == "mobile"
    assert controller.split.get_orientation() == Gtk.Orientation.HORIZONTAL
    assert controller.list_scroller.get_min_content_height() == 120


def test_permissions_narrow_mode_uses_stack_not_vertical_paned() -> None:
    window = _dummy_window()
    host = Gtk.Box()
    controller = PermissionsPageController(window, host, window.history_store)
    host.show_all()
    controller.sync_responsive_mode(600)
    assert controller.responsive.get_visible_child_name() == "mobile"
    assert controller.split.get_orientation() == Gtk.Orientation.HORIZONTAL
