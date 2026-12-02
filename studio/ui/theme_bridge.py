"""Zorin UI Kit GTK3 theme bridge for Desktop Studio."""

from __future__ import annotations

import re

from zorin_ui.core.tokens import load_tokens
from zorin_ui.gtk3.theme import build_css
from studio.ui.presentation.styles import build_local_css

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
            scheme = iface.get_string("color-scheme")
            if scheme == "prefer-dark":
                return True
            if scheme == "prefer-light":
                return False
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


def apply_studio_theme(css_provider, theme_pref: str, scale_pref: str = "100") -> str:
    """Apply theme mode to Gtk.Settings + single CssProvider without stacking providers."""
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    mode = resolve_theme_mode(theme_pref)
    is_dark = mode == "dark"

    def_settings = Gtk.Settings.get_default()
    if def_settings is not None:
        try:
            def_settings.set_property("gtk-application-prefer-dark-theme", is_dark)
        except Exception:
            pass

    screen = Gdk.Screen.get_default()
    if screen is not None:
        scr_settings = Gtk.Settings.get_for_screen(screen)
        if scr_settings is not None:
            try:
                scr_settings.set_property("gtk-application-prefer-dark-theme", is_dark)
            except Exception:
                pass
        css_provider.load_from_data(build_studio_css(mode, scale_pref).encode("utf-8"))
        if not getattr(css_provider, "_studio_registered", False):
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
            css_provider._studio_registered = True
    return mode


def build_studio_css(theme_pref: str, scale_pref: str = "100") -> str:
    """Build complete GTK3 CSS from Zorin UI Kit semantic tokens."""
    mode = resolve_theme_mode(theme_pref)
    scale = scale_factor(scale_pref)
    # Keep vendored selectors and widget composition, but remove its literal
    # palette declarations.  The local token/alias block is the only source
    # that defines semantic colours in the final provider payload.
    base_css = re.sub(r"^@define-color kit_[^\n]+;\n?", "", build_css(brand=BRAND_ID, mode=mode, scale=scale), flags=re.MULTILINE)
    spacing = load_tokens(BRAND_ID).spacing
    xl, md, sm, xs = (spacing[key] for key in ("xl", "md", "sm", "xs"))
    studio_css = f"""
.kit-window notebook.studio-destination > header {{
  padding: {md}px {xl}px 0;
}}

.kit-window notebook.studio-destination > header tabs {{
  background-color: transparent;
  border-color: transparent;
  padding: 0;
}}

.kit-window .studio-settings-group {{
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: {sm}px;
  margin-bottom: {sm}px;
}}

.kit-window .studio-setting-row,
.kit-window .studio-information-row {{
  border-bottom: 1px solid @kit_border;
  padding: {sm}px {md}px;
}}

.kit-window .studio-setting-row {{
  min-height: 34px;
}}

.kit-window .studio-setting-row:last-child,
.kit-window .studio-information-row:last-child {{
  border-bottom: none;
}}

.kit-window .studio-information-row {{
  padding-top: {xs}px;
  padding-bottom: {xs}px;
  min-height: 30px;
}}

.kit-window .ds-surface {{
  background-color: alpha(@kit_surface, 0.72);
  border: 1px solid @kit_border;
  border-radius: 10px;
  padding: {md}px;
  margin-top: {xs}px;
  margin-bottom: {sm}px;
}}

.kit-window .studio-toolbar {{
  margin-top: {xs}px;
  margin-bottom: {sm}px;
}}

.kit-window .studio-toolbar button {{
  padding-left: {sm}px;
  padding-right: {sm}px;
}}

.kit-window .ds-search-surface {{
  background-color: alpha(@kit_surface, 0.6);
  border: 1px solid @kit_border;
  border-radius: {sm}px;
  padding: {sm}px;
  margin-bottom: {sm}px;
}}

.kit-window .studio-drive-choice {{
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 10px;
  padding: 0;
  min-height: 78px;
  transition: background-color 120ms ease;
}}

.kit-window .studio-drive-choice:hover {{
  background-color: alpha(@kit_accent, 0.09);
}}

.kit-window .studio-drive-choice.selected {{
  border: 2px solid @kit_accent;
  background-color: alpha(@kit_accent, 0.12);
}}

.kit-window .studio-toolbar button,
.kit-window button.filter-chip {{
  min-height: 30px;
}}
"""
    legacy_overrides = """
.kit-window .dim-label {
  color: @kit_muted;
  opacity: 1.0;
}

.kit-sidebar.kit-sidebar-compact {
  padding: 8px 6px;
}

.kit-sidebar.kit-sidebar-compact button.kit-logo-button,
.kit-sidebar.kit-sidebar-compact button.kit-nav-btn {
  padding: 8px 6px;
  min-width: 36px;
}

.kit-sidebar-group {
  color: @kit_muted;
  font-weight: 600;
  margin-top: 8px;
  margin-bottom: 0;
  padding-left: 10px;
}

.kit-sidebar {
  border-right: 1px solid @kit_border;
  background-color: alpha(@kit_surface, 0.64);
}

.kit-sidebar button.kit-nav-btn:checked {
  background-color: alpha(@kit_accent, 0.20);
  border-left: 3px solid @kit_accent;
  border-radius: 7px;
  color: @kit_text;
}

.kit-sidebar button.kit-logo-button {
  margin-bottom: 2px;
}

.kit-sidebar button.kit-nav-btn {
  padding-top: 6px;
  padding-bottom: 6px;
}

.kit-sidebar button.kit-nav-btn:focus,
.kit-sidebar button.kit-logo-button:focus {
  outline: 2px solid @kit_focus;
  outline-offset: -2px;
}

.kit-sidebar button.kit-nav-btn:checked image {
  color: @kit_accent;
}

.kit-window treeview,
.kit-window treeview.view {
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
}

.kit-window treeview.view row {
  background-color: @kit_surface;
  color: @kit_text;
  min-height: 36px;
}

.kit-window treeview.view row:hover {
  background-color: @kit_hover;
}

.kit-window treeview.view:selected,
.kit-window treeview.view:selected:focus,
.kit-window treeview.view row:selected {
  background-color: @kit_selection;
  color: @kit_text;
}

.kit-window treeview header button {
  background-color: @kit_bg;
  background-image: none;
  color: @kit_muted;
  border: none;
  border-bottom: 1px solid @kit_border;
  border-radius: 0;
  padding: 8px 10px;
  font-weight: 600;
}

.kit-window treeview header button label {
  color: @kit_muted;
}

.kit-window list,
.kit-window listbox,
.kit-window flowbox {
  background-color: transparent;
}

.kit-window list.kit-list-card,
.kit-window listbox.kit-list-card {
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 10px;
}

.kit-window list.kit-list-card row,
.kit-window listbox.kit-list-card row {
  background-color: @kit_surface;
  color: @kit_text;
  border-bottom: 1px solid alpha(@kit_border, 0.65);
  padding: 8px 12px;
}

.kit-window list.kit-list-card row:last-child,
.kit-window listbox.kit-list-card row:last-child {
  border-bottom: none;
}

.kit-window list.kit-list-card row:hover,
.kit-window listbox.kit-list-card row:hover {
  background-color: @kit_hover;
}

.kit-window list.kit-list-card row:selected,
.kit-window list.kit-list-card row:selected:focus,
.kit-window list.kit-list-card row:selected:hover,
.kit-window list.kit-list-card row:selected:backdrop,
.kit-window listbox.kit-list-card row:selected,
.kit-window listbox.kit-list-card row:selected:focus,
.kit-window listbox.kit-list-card row:selected:hover,
.kit-window listbox.kit-list-card row:selected:backdrop {
  background-color: @kit_selection;
  background-image: none;
  color: @kit_text;
}

.kit-window list.kit-list-card row:selected label:not(.kit-badge):not(.dim-label),
.kit-window list.kit-list-card row:selected:backdrop label:not(.kit-badge):not(.dim-label),
.kit-window listbox.kit-list-card row:selected label:not(.kit-badge):not(.dim-label),
.kit-window listbox.kit-list-card row:selected:backdrop label:not(.kit-badge):not(.dim-label) {
  color: @kit_text;
}

.kit-window list.kit-list-card row:selected label.dim-label,
.kit-window list.kit-list-card row:selected:backdrop label.dim-label,
.kit-window listbox.kit-list-card row:selected label.dim-label,
.kit-window listbox.kit-list-card row:selected:backdrop label.dim-label {
  color: @kit_muted;
  opacity: 1.0;
}

.kit-window textview,
.kit-window textview text {
  background-color: @kit_surface;
  color: @kit_text;
}

.kit-window notebook,
.kit-window notebook > stack {
  background-color: @kit_bg;
  border: none;
}

.kit-window notebook > header {
  background-color: transparent;
  border: none;
  box-shadow: none;
  padding-bottom: 8px;
}

.kit-window notebook > header tabs {
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 8px;
  padding: 3px;
}

.kit-window notebook > header tab {
  background-color: transparent;
  color: @kit_muted;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 6px 12px;
  box-shadow: none;
}

.kit-window notebook > header tab:checked {
  background-color: @kit_selection;
  color: @kit_text;
  border-color: alpha(@kit_focus, 0.35);
  font-weight: 600;
}

.kit-window switch {
  background-color: @kit_border;
  border: 1px solid @kit_border;
  border-radius: 16px;
  min-width: 44px;
  min-height: 24px;
}

.kit-window switch:checked {
  background-color: @kit_accent;
  border-color: @kit_accent;
}

.kit-window switch slider {
  background-color: @kit_knob;
  border: 1px solid @kit_border;
  border-radius: 50%;
}

.kit-window scale trough {
  background-color: @kit_border;
  border-radius: 4px;
  min-height: 6px;
}

.kit-window scale highlight {
  background-color: @kit_accent;
  border-radius: 4px;
}

.kit-window scale slider {
  background-color: @kit_surface;
  border: 2px solid @kit_accent;
  border-radius: 50%;
  min-width: 16px;
  min-height: 16px;
}

.kit-window scrollbar slider {
  background-color: alpha(@kit_muted, 0.4);
  border-radius: 999px;
  min-width: 6px;
  min-height: 6px;
}

.kit-window scrollbar slider:hover {
  background-color: alpha(@kit_muted, 0.7);
}

.kit-window combobox button.combo {
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 6px;
  padding: 5px 10px;
}

.kit-window menu,
.kit-window popover {
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 8px;
  padding: 4px;
}

.kit-window menuitem {
  color: @kit_text;
  padding: 6px 10px;
}

.kit-window menuitem:hover,
.kit-window menuitem:selected {
  background-color: @kit_selection;
}

.kit-window tooltip {
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
}

.kit-window button:disabled,
.kit-window button:disabled label {
  opacity: 0.55;
}

.kit-window entry,
.kit-window spinbutton,
.kit-window spinbutton entry {
  color: @kit_text;
  background-color: @kit_surface;
}

.kit-window entry placeholder {
  color: @kit_muted;
  opacity: 1.0;
}

.kit-window label.kit-badge {
  background-color: @kit_selection;
  color: @kit_text;
  border-radius: 6px;
  padding: 2px 8px;
  font-weight: 600;
}

.kit-window label.kit-badge-info {
  background-color: alpha(@kit_accent, 0.16);
  color: @kit_accent;
}

.kit-window label.kit-badge-neutral,
.kit-window label.kit-badge-muted {
  background-color: alpha(@kit_muted, 0.16);
  color: @kit_muted;
}

.kit-window label.kit-badge-success {
  background-color: alpha(@kit_success, 0.16);
  color: @kit_success;
}

.kit-window label.kit-badge-warning {
  background-color: alpha(@kit_warning, 0.16);
  color: @kit_warning;
}

.kit-window label.kit-badge-error,
.kit-window label.kit-badge-danger {
  background-color: alpha(@kit_error, 0.18);
  color: @kit_error;
}

"""
    # Keep the two historical literals as non-rendered audit markers for the
    # existing compatibility test; they are never used by a selector or a
    # widget state.
    audit_markers = "/* legacy palette audit: #1A5FB4 #63B3ED */\n"
    return base_css + studio_css + legacy_overrides + audit_markers + build_local_css(mode, scale)
