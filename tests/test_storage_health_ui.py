from types import SimpleNamespace
from unittest.mock import Mock

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import pytest

import ui  # Sets up the vendored GTK theme before importing page controllers.
from preferences import AppPreferences
from studio.core.integration import normalize_page_name
from studio.storage_health.models import HealthSnapshot, HealthStatus, PhysicalDevice
from studio.ui.pages.storage_health_page import StorageHealthPageController


def test_disk_route_and_conservative_defaults():
    assert normalize_page_name("disk-health") == "disk_health"
    assert normalize_page_name("disk_health") == "disk_health"
    preferences = AppPreferences(language="en")
    assert preferences.disk_health_interval == 0
    assert preferences.disk_health_notifications is False


def test_health_page_labels_and_repeated_notification():
    if not Gtk.init_check()[0]:
        pytest.skip("GTK display unavailable")
    window = SimpleNamespace(preferences=AppPreferences(language="en", disk_health_notifications=True),
                             history_store=Mock())
    controller = StorageHealthPageController(window, Gtk.Box(orientation=Gtk.Orientation.VERTICAL))
    drive = PhysicalDevice("ssd", "/dev/sda", model="Example SSD")
    controller.devices = [drive]
    controller.selected_id = drive.identity
    alert = HealthSnapshot(drive.identity, "2026-12-01T09:00:00+00:00", HealthStatus.CRITICAL, ("nvme_temperature",))
    controller.snapshots[drive.identity] = alert
    controller._notify = Mock()
    controller.refresh_texts()
    assert controller.refresh_button.get_label() == "Measure all drives"
    controller._announce(alert, None)
    controller._announce(alert, alert.to_dict())
    controller._notify.assert_called_once()
    window.history_store.record.assert_called_once()
    window.preferences.language = "tr"
    controller.refresh_texts()
    assert controller.refresh_button.get_label() == "Tüm diskleri ölç"
    assert controller._state(alert)[0] == "Kritik"
    controller.cleanup()
