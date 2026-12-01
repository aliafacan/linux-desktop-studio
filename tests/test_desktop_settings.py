"""Unit tests for safe capability-gated Advanced Desktop Settings."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

import pytest

from studio.desktop_settings import DesktopSettingsService, detect_shortcut_conflicts


class FakeGSettingsAdapter:
    def __init__(self, schemas: dict[str, dict[str, Any]], *, readonly: set[tuple[str, str]] | None = None):
        self.schemas = {s: dict(k) for s, k in schemas.items()}
        self.readonly = readonly or set()

    def has_schema(self, schema: str) -> bool:
        return schema in self.schemas

    def has_key(self, schema: str, key: str) -> bool:
        return key in self.schemas.get(schema, {})

    def is_writable(self, schema: str, key: str) -> bool:
        return self.has_key(schema, key) and (schema, key) not in self.readonly

    def get_value(self, schema: str, key: str) -> Any:
        return self.schemas[schema][key]

    def set_value(self, schema: str, key: str, value: Any) -> bool:
        self.schemas[schema][key] = value
        return True

    def reset_key(self, schema: str, key: str) -> bool:
        return True


def test_desktop_settings_validates_schema_key_range_writability_and_readback() -> None:
    adapter = FakeGSettingsAdapter(
        {
            "org.gnome.desktop.interface": {
                "enable-animations": True,
                "text-scaling-factor": 1.0,
                "color-scheme": "default",
            },
            "org.gnome.mutter": {
                "center-new-windows": False,
            },
        },
        readonly={("org.gnome.mutter", "center-new-windows")},
    )
    svc = DesktopSettingsService(adapter=adapter)

    supported = svc.list_supported_settings()
    assert len(supported) == 4

    # Valid update
    res_ok = svc.apply_setting("interface_text_scaling", 1.25)
    assert res_ok.ok is True
    assert res_ok.previous_value == 1.0
    assert res_ok.verified_value == 1.25

    # Out-of-range
    res_range = svc.apply_setting("interface_text_scaling", 9.0)
    assert res_range.ok is False
    assert "max" in res_range.error

    # Invalid enum
    res_enum = svc.apply_setting("interface_color_scheme", "neon-pink")
    assert res_enum.ok is False

    # Read-only key
    res_ro = svc.apply_setting("mutter_center_new_windows", True)
    assert res_ro.ok is False
    assert "read-only" in res_ro.error

    # Missing schema
    res_missing = svc.apply_setting("touchpad_tap_to_click", True)
    assert res_missing.ok is False
    assert "Schema not installed" in res_missing.error


def test_detect_shortcut_conflicts() -> None:
    conflicts = detect_shortcut_conflicts(
        {
            "term": "<Control><Alt>t",
            "files": "<Super>e",
            "custom1": "<Control><Alt>t",
            "none1": "disabled",
            "none2": "",
        }
    )
    assert len(conflicts) == 1
    assert conflicts[0].accel == "<Control><Alt>t"
    assert conflicts[0].ids == ("custom1", "term")


def test_titlebar_layout_moves_only_the_requested_button():
    from studio.ui.pages.desktop_settings_page import _move_layout_button

    original = "appmenu,spacer:minimize,maximize,close"
    assert _move_layout_button(original, "close", "left") == "appmenu,spacer,close:minimize,maximize"
    assert _move_layout_button(original, "minimize", "hidden") == "appmenu,spacer:maximize,close"


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="GTK display required")
def test_page_only_shows_undo_while_a_setting_differs_from_its_original_value(tmp_path):
    from studio.core.history import ActionHistoryStore
    from studio.ui.pages.desktop_settings_page import DesktopSettingsPageController, Gtk

    key = "interface_enable_animations"
    adapter = FakeGSettingsAdapter({"org.gnome.desktop.interface": {"enable-animations": True}})
    service = DesktopSettingsService(adapter=adapter)
    window = SimpleNamespace(preferences=SimpleNamespace(language="en"))
    page = DesktopSettingsPageController(window, Gtk.Box(), ActionHistoryStore(tmp_path / "history"), service)
    items = service.list_supported_settings()
    page._on_loaded(items)
    setting, _ = items[0]
    undo = page._undo_buttons[key]
    assert not undo.get_visible()
    assert page._apply(setting, True)
    assert not undo.get_visible()
    assert page._apply(setting, False)
    assert undo.get_visible()
    assert page._apply(setting, True)
    assert not undo.get_visible()
