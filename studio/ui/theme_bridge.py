"""Zorin UI Kit GTK3 theme bridge for Zorin Desktop Studio."""

from __future__ import annotations

from zorin_ui.gtk3.theme import build_css

BRAND_ID = "desktop-studio"
SCALE_MAP: dict[str, float] = {
    "90": 0.9,
    "100": 1.0,
    "110": 1.1,
    "125": 1.25,
}


def detect_system_dark() -> bool:
    """Detect whether the active desktop theme prefers dark mode."""
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        schema_source = Gio.SettingsSchemaSource.get_default()
        if schema_source is not None and schema_source.lookup("org.gnome.desktop.interface", True) is not None:
            iface = Gio.Settings.new("org.gnome.desktop.interface")
            if iface.get_string("color-scheme") == "prefer-dark":
                return True
            if iface.get_string("gtk-theme").lower().endswith("-dark"):
                return True
    except Exception:
        pass

    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        settings = Gtk.Settings.get_default()
        if settings is not None:
            theme_name = settings.get_property("gtk-theme-name") or ""
            if str(theme_name).lower().endswith("-dark"):
                return True
    except Exception:
        pass

    return False


def resolve_theme_mode(theme_pref: str) -> str:
    """Resolve 'system'/'dark'/'light' into 'dark' or 'light'."""
    if theme_pref == "dark":
        return "dark"
    if theme_pref == "light":
        return "light"
    return "dark" if detect_system_dark() else "light"


def scale_factor(scale_pref: str) -> float:
    """Convert string percentage scale into numeric multiplier."""
    return SCALE_MAP.get(str(scale_pref), 1.0)


def build_studio_css(theme_pref: str, scale_pref: str = "100") -> str:
    """Build GTK3 CSS from Zorin UI Kit tokens with minimal studio layout rules."""
    mode = resolve_theme_mode(theme_pref)
    scale = scale_factor(scale_pref)
    base_css = build_css(brand=BRAND_ID, mode=mode, scale=scale)
    return base_css + """
.kit-sidebar-group {
  color: @kit_muted;
  font-weight: 600;
  margin-top: 10px;
  margin-bottom: 2px;
  padding-left: 10px;
}

.kit-window treeview.data-table {
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 8px;
}

.kit-window treeview.data-table:selected {
  background-color: @kit_selection;
  color: @kit_text;
}

.kit-window frame.preview-frame > border {
  border-color: @kit_border;
  border-radius: 10px;
}
"""
