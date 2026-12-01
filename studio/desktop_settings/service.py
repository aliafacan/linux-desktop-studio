"""Safe GSettings wrapper with schema, key, type, range, writability, and read-back checks."""

from __future__ import annotations

from typing import Any, Protocol

from studio.desktop_settings.models import (
    DesktopSettingChange,
    DesktopSettingDescriptor,
    ShortcutConflict,
)


DESKTOP_SETTINGS_CATALOG: tuple[DesktopSettingDescriptor, ...] = (
    # Window behavior
    DesktopSettingDescriptor(
        "wm_focus_mode", "windows", "org.gnome.desktop.wm.preferences", "focus-mode",
        "enum", choices=("click", "sloppy", "mouse"),
    ),
    DesktopSettingDescriptor(
        "wm_button_layout", "windows", "org.gnome.desktop.wm.preferences", "button-layout", "str",
    ),
    DesktopSettingDescriptor(
        "wm_double_click", "windows", "org.gnome.desktop.wm.preferences", "action-double-click-titlebar",
        "enum", choices=("toggle-maximize", "toggle-shade", "minimize", "none"),
    ),
    DesktopSettingDescriptor(
        "mutter_center_new_windows", "windows", "org.gnome.mutter", "center-new-windows", "bool",
    ),
    DesktopSettingDescriptor(
        "mutter_attach_modal_dialogs", "windows", "org.gnome.mutter", "attach-modal-dialogs", "bool",
    ),
    # Animation & appearance
    DesktopSettingDescriptor(
        "interface_enable_animations", "appearance", "org.gnome.desktop.interface", "enable-animations", "bool",
    ),
    DesktopSettingDescriptor(
        "interface_color_scheme", "appearance", "org.gnome.desktop.interface", "color-scheme",
        "enum", choices=("default", "prefer-dark", "prefer-light"),
    ),
    DesktopSettingDescriptor(
        "interface_text_scaling", "appearance", "org.gnome.desktop.interface", "text-scaling-factor",
        "float", min_value=0.5, max_value=3.0,
    ),
    DesktopSettingDescriptor(
        "interface_font_name", "appearance", "org.gnome.desktop.interface", "font-name", "str",
    ),
    DesktopSettingDescriptor(
        "interface_cursor_size", "appearance", "org.gnome.desktop.interface", "cursor-size",
        "int", min_value=16, max_value=96,
    ),
    DesktopSettingDescriptor(
        "interface_cursor_theme", "appearance", "org.gnome.desktop.interface", "cursor-theme", "str",
    ),
    # Keyboard & mouse
    DesktopSettingDescriptor(
        "mouse_speed", "input", "org.gnome.desktop.peripherals.mouse", "speed",
        "float", min_value=-1.0, max_value=1.0,
    ),
    DesktopSettingDescriptor(
        "mouse_natural_scroll", "input", "org.gnome.desktop.peripherals.mouse", "natural-scroll", "bool",
    ),
    DesktopSettingDescriptor(
        "touchpad_tap_to_click", "input", "org.gnome.desktop.peripherals.touchpad", "tap-to-click", "bool",
    ),
    DesktopSettingDescriptor(
        "touchpad_natural_scroll", "input", "org.gnome.desktop.peripherals.touchpad", "natural-scroll", "bool",
    ),
    DesktopSettingDescriptor(
        "touchpad_speed", "input", "org.gnome.desktop.peripherals.touchpad", "speed",
        "float", min_value=-1.0, max_value=1.0,
    ),
    DesktopSettingDescriptor(
        "keyboard_repeat", "input", "org.gnome.desktop.peripherals.keyboard", "repeat", "bool",
    ),
    DesktopSettingDescriptor(
        "keyboard_delay", "input", "org.gnome.desktop.peripherals.keyboard", "delay",
        "int", min_value=100, max_value=2000,
    ),
    # Workspaces
    DesktopSettingDescriptor(
        "mutter_dynamic_workspaces", "workspaces", "org.gnome.mutter", "dynamic-workspaces", "bool",
    ),
    DesktopSettingDescriptor(
        "wm_num_workspaces", "workspaces", "org.gnome.desktop.wm.preferences", "num-workspaces",
        "int", min_value=1, max_value=36,
    ),
    DesktopSettingDescriptor(
        "mutter_workspaces_primary_only", "workspaces", "org.gnome.mutter", "workspaces-only-on-primary", "bool",
    ),
)

_BY_ID: dict[str, DesktopSettingDescriptor] = {d.setting_id: d for d in DESKTOP_SETTINGS_CATALOG}


class GSettingsAdapter(Protocol):
    def has_schema(self, schema: str) -> bool: ...
    def has_key(self, schema: str, key: str) -> bool: ...
    def is_writable(self, schema: str, key: str) -> bool: ...
    def get_value(self, schema: str, key: str) -> Any: ...
    def set_value(self, schema: str, key: str, value: Any) -> bool: ...
    def reset_key(self, schema: str, key: str) -> bool: ...


class GioGSettingsAdapter:
    """Real Gio.Settings adapter with strict schema/key/writability introspection."""

    def _lookup_schema(self, schema: str):
        from gi.repository import Gio  # pyright: ignore[reportMissingModuleSource]

        source = Gio.SettingsSchemaSource.get_default()
        if source is None:
            return None
        return source.lookup(schema, True)

    def has_schema(self, schema: str) -> bool:
        try:
            return self._lookup_schema(schema) is not None
        except Exception:
            return False

    def has_key(self, schema: str, key: str) -> bool:
        try:
            sc = self._lookup_schema(schema)
            return bool(sc is not None and sc.has_key(key))
        except Exception:
            return False

    def is_writable(self, schema: str, key: str) -> bool:
        if not self.has_key(schema, key):
            return False
        from gi.repository import Gio  # pyright: ignore[reportMissingModuleSource]

        return bool(Gio.Settings.new(schema).is_writable(key))

    def get_value(self, schema: str, key: str) -> Any:
        from gi.repository import Gio  # pyright: ignore[reportMissingModuleSource]

        return Gio.Settings.new(schema).get_value(key).unpack()

    def set_value(self, schema: str, key: str, value: Any) -> bool:
        from gi.repository import Gio, GLib  # pyright: ignore[reportMissingModuleSource]

        s = Gio.Settings.new(schema)
        current = s.get_value(key)
        variant = GLib.Variant(current.get_type_string(), value)
        ok = bool(s.set_value(key, variant))
        Gio.Settings.sync()
        return ok

    def reset_key(self, schema: str, key: str) -> bool:
        from gi.repository import Gio  # pyright: ignore[reportMissingModuleSource]

        s = Gio.Settings.new(schema)
        s.reset(key)
        Gio.Settings.sync()
        return True


def _validate_value(desc: DesktopSettingDescriptor, value: Any) -> Any:
    if desc.value_type == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{desc.setting_id} requires bool, got {type(value).__name__}")
        return value
    if desc.value_type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{desc.setting_id} requires int")
        if desc.min_value is not None and value < desc.min_value:
            raise ValueError(f"{desc.setting_id} value {value} < min {desc.min_value}")
        if desc.max_value is not None and value > desc.max_value:
            raise ValueError(f"{desc.setting_id} value {value} > max {desc.max_value}")
        return value
    if desc.value_type == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{desc.setting_id} requires float")
        fval = float(value)
        if desc.min_value is not None and fval < desc.min_value:
            raise ValueError(f"{desc.setting_id} value {fval} < min {desc.min_value}")
        if desc.max_value is not None and fval > desc.max_value:
            raise ValueError(f"{desc.setting_id} value {fval} > max {desc.max_value}")
        return fval
    if desc.value_type == "enum":
        sval = str(value)
        if desc.choices and sval not in desc.choices:
            raise ValueError(f"{desc.setting_id} invalid choice {sval!r}; expected {desc.choices}")
        return sval
    if not isinstance(value, str):
        raise ValueError(f"{desc.setting_id} requires str")
    return value


class DesktopSettingsService:
    """Capability-gated desktop settings reader/writer with full pre/post validation."""

    def __init__(self, adapter: GSettingsAdapter | None = None):
        self.adapter = adapter or GioGSettingsAdapter()

    def list_supported_settings(self, category: str | None = None) -> list[tuple[DesktopSettingDescriptor, Any]]:
        items: list[tuple[DesktopSettingDescriptor, Any]] = []
        for desc in DESKTOP_SETTINGS_CATALOG:
            if category and desc.category != category:
                continue
            if not self.adapter.has_schema(desc.schema) or not self.adapter.has_key(desc.schema, desc.key):
                continue
            items.append((desc, self.adapter.get_value(desc.schema, desc.key)))
        return items

    def apply_setting(self, setting_id: str, value: Any) -> DesktopSettingChange:
        desc = _BY_ID.get(setting_id)
        if desc is None:
            return DesktopSettingChange(setting_id, "", "", None, value, None, False, f"Unknown setting: {setting_id}")

        if not self.adapter.has_schema(desc.schema):
            return DesktopSettingChange(
                setting_id, desc.schema, desc.key, None, value, None, False,
                f"Schema not installed: {desc.schema}",
            )
        if not self.adapter.has_key(desc.schema, desc.key):
            return DesktopSettingChange(
                setting_id, desc.schema, desc.key, None, value, None, False,
                f"Key not found: {desc.schema}.{desc.key}",
            )
        if not self.adapter.is_writable(desc.schema, desc.key):
            return DesktopSettingChange(
                setting_id, desc.schema, desc.key, None, value, None, False,
                f"Key is read-only / locked by policy: {desc.schema}.{desc.key}",
            )

        try:
            validated = _validate_value(desc, value)
        except ValueError as exc:
            return DesktopSettingChange(
                setting_id, desc.schema, desc.key, None, value, None, False, str(exc)
            )

        previous = self.adapter.get_value(desc.schema, desc.key)
        wrote = self.adapter.set_value(desc.schema, desc.key, validated)
        verified = self.adapter.get_value(desc.schema, desc.key)
        ok = bool(wrote and verified == validated)
        return DesktopSettingChange(
            setting_id=setting_id,
            schema=desc.schema,
            key=desc.key,
            previous_value=previous,
            new_value=validated,
            verified_value=verified,
            ok=ok,
            error="" if ok else "Read-back verification failed",
        )


def detect_shortcut_conflicts(bindings: dict[str, str]) -> list[ShortcutConflict]:
    """Detect duplicate accelerator strings across shortcut IDs."""
    by_accel: dict[str, list[str]] = {}
    for sid, accel in bindings.items():
        norm = accel.strip()
        if not norm or norm.lower() == "disabled":
            continue
        by_accel.setdefault(norm, []).append(sid)
    return [
        ShortcutConflict(accel=accel, ids=tuple(sorted(ids)))
        for accel, ids in sorted(by_accel.items())
        if len(ids) >= 2
    ]
