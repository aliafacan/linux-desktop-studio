from __future__ import annotations

from zorin_ui.core.tokens import load_tokens


def build_css(brand: str, mode: str, scale: float = 1.0) -> str:
    resolved_mode = "dark" if mode == "dark" else "light"
    p = load_tokens(brand).palette(resolved_mode)
    sidebar_bg = "#191B1C" if resolved_mode == "dark" else "#EDF0F2"
    selection_bg = "#364650" if resolved_mode == "dark" else "#DBEAF4"
    hover_bg = "#343738" if resolved_mode == "dark" else "#EDF0F2"
    body_pt = round(10.5 * scale, 3)
    nav_pt = round(11.25 * scale, 3)
    logo_pt = round(13.5 * scale, 3)
    title_pt = round(16.0 * scale, 3)
    caption_pt = round(9.0 * scale, 3)
    return f"""
@define-color kit_bg {p['background']};
@define-color kit_surface {p['surface']};
@define-color kit_raised {p['surfaceRaised']};
@define-color kit_sidebar {sidebar_bg};
@define-color kit_selection {selection_bg};
@define-color kit_hover {hover_bg};
@define-color kit_text {p['textPrimary']};
@define-color kit_muted {p['textSecondary']};
@define-color kit_border {p['border']};
@define-color kit_accent {p['actionPrimary']};
@define-color kit_on_accent {p['onActionPrimary']};
@define-color kit_focus {p['focus']};
@define-color kit_success {p['success']};
@define-color kit_warning {p['warning']};
@define-color kit_error {p['error']};

window.kit-window,
dialog.kit-window,
messagedialog.kit-window {{
  background-color: @kit_bg;
  color: @kit_text;
  font-size: {body_pt}pt;
}}

.kit-window label,
.kit-window entry,
.kit-window button {{
  font-size: {body_pt}pt;
}}

.kit-window scrolledwindow,
.kit-window viewport,
.kit-window stack {{
  background-color: transparent;
}}

.kit-window headerbar,
headerbar.kit-headerbar {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border-bottom: 1px solid @kit_border;
  box-shadow: none;
  min-height: 44px;
}}

.kit-window headerbar label.title,
headerbar.kit-headerbar label.title {{
  color: @kit_text;
  font-weight: 600;
}}

.kit-window headerbar label.subtitle,
headerbar.kit-headerbar label.subtitle {{
  color: @kit_muted;
  font-size: {caption_pt}pt;
}}

.kit-window headerbar button.titlebutton {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 6px;
  box-shadow: none;
  padding: 3px;
  margin: 0 2px;
  min-width: 28px;
  min-height: 28px;
}}

.kit-window headerbar button.titlebutton:hover {{
  background-color: @kit_hover;
}}

.kit-window headerbar button.titlebutton.close:hover {{
  background-color: @kit_error;
  border-color: @kit_error;
  color: #FFFFFF;
}}

.kit-window entry {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 6px;
  padding: 6px 10px;
  box-shadow: none;
}}

.kit-window entry:focus {{
  border-color: @kit_focus;
}}

.kit-window entry placeholder {{
  color: @kit_muted;
  opacity: 1;
}}

.kit-window .dim-label {{
  color: @kit_muted;
}}

.kit-window .kit-caption {{
  color: @kit_muted;
  font-size: {caption_pt}pt;
}}

.kit-window .kit-title {{
  color: @kit_text;
  font-size: {title_pt}pt;
  font-weight: 600;
}}

.kit-window .kit-section-title {{
  color: @kit_text;
  font-size: {round(12.5 * scale, 3)}pt;
  font-weight: 600;
}}

.kit-sidebar {{
  background-color: @kit_sidebar;
  border-right: 1px solid @kit_border;
  padding: 12px 8px;
}}

.kit-sidebar button.kit-logo-button {{
  background-color: transparent;
  background-image: none;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 8px 10px;
  margin-bottom: 10px;
  color: @kit_text;
  box-shadow: none;
}}

.kit-sidebar button.kit-logo-button:hover {{
  background-color: @kit_hover;
}}

.kit-sidebar button.kit-logo-button image {{
  color: @kit_accent;
}}

.kit-sidebar button.kit-logo-button label {{
  font-size: {logo_pt}pt;
  font-weight: 700;
}}

.kit-sidebar button.kit-nav-btn {{
  background-color: transparent;
  background-image: none;
  color: @kit_text;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 7px 12px;
  box-shadow: none;
  text-shadow: none;
}}

.kit-sidebar button.kit-nav-btn label {{
  font-size: {nav_pt}pt;
}}

.kit-sidebar button.kit-nav-btn:hover {{
  background-color: @kit_hover;
}}

.kit-sidebar button.kit-nav-btn:checked {{
  background-color: @kit_selection;
  border-color: alpha(@kit_focus, 0.35);
  color: @kit_text;
}}

.kit-sidebar button.kit-nav-btn:checked label,
.kit-sidebar button.kit-nav-btn:checked image {{
  color: @kit_text;
  font-weight: 600;
}}

.kit-content {{
  padding: 20px 24px;
}}

.kit-card {{
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 10px;
  padding: 16px;
}}

.kit-window button:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action) {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 6px;
  padding: 6px 12px;
  min-height: 22px;
  box-shadow: none;
  text-shadow: none;
}}

.kit-window button:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action):hover {{
  background-color: @kit_hover;
}}

.kit-window button.flat {{
  background-color: transparent;
  border-color: transparent;
}}

.kit-window button.icon-button {{
  min-width: 24px;
  min-height: 24px;
  padding: 6px;
}}

.kit-window button.filter-chip {{
  border-radius: 6px;
  padding: 4px 10px;
  min-height: 20px;
}}

.kit-window button.filter-chip:checked {{
  background-color: @kit_selection;
  border-color: @kit_focus;
  color: @kit_text;
  font-weight: 600;
}}

.kit-window button label,
.kit-window button image {{
  color: inherit;
}}

.kit-window button.suggested-action {{
  background-color: @kit_accent;
  background-image: none;
  color: @kit_on_accent;
  border-color: @kit_accent;
  font-weight: 600;
}}

.kit-window button.suggested-action:hover {{
  background-color: shade(@kit_accent, 0.92);
}}

.kit-window button.destructive-action {{
  background-color: @kit_error;
  background-image: none;
  color: #FFFFFF;
  border-color: @kit_error;
  font-weight: 600;
}}

.kit-window button.destructive-action:hover {{
  background-color: shade(@kit_error, 0.92);
}}

.kit-window combobox button.combo {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border: 1px solid @kit_border;
  border-radius: 6px;
  padding: 6px 12px;
  min-height: 22px;
}}

.kit-window combobox menu,
.kit-window menu,
.kit-window popover {{
  background-color: @kit_surface;
  color: @kit_text;
  border: 1px solid @kit_border;
}}

.kit-window menuitem {{
  color: @kit_text;
  padding: 6px 12px;
}}

.kit-window menuitem:hover {{
  background-color: @kit_selection;
}}

.kit-window checkbutton {{
  color: @kit_text;
}}

.kit-window checkbutton check {{
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 4px;
  min-width: 16px;
  min-height: 16px;
  color: @kit_on_accent;
}}

.kit-window checkbutton check:checked {{
  background-color: @kit_accent;
  border-color: @kit_accent;
  color: @kit_on_accent;
  -gtk-icon-source: -gtk-icontheme("object-select-symbolic");
}}

.kit-window switch {{
  background-color: @kit_border;
  background-image: none;
  border: 1px solid @kit_border;
  border-radius: 16px;
  box-shadow: none;
}}

.kit-window switch:checked {{
  background-color: @kit_accent;
  background-image: none;
  border-color: @kit_accent;
  box-shadow: none;
}}

.kit-window switch slider {{
  background-color: @kit_surface;
  background-image: none;
  border: 1px solid @kit_border;
  border-radius: 50%;
  box-shadow: none;
}}

.kit-window infobar {{
  background-color: @kit_surface;
  color: @kit_text;
  border-bottom: 1px solid @kit_border;
  padding: 6px 12px;
}}

.kit-window progressbar trough {{
  background-color: alpha(@kit_text, 0.10);
  border-radius: 999px;
  min-height: 8px;
  border: none;
}}

.kit-window progressbar progress {{
  background-color: @kit_accent;
  border-radius: 999px;
  min-height: 8px;
  border: none;
}}

.kit-window list.kit-list-card,
.kit-window listbox.kit-list-card {{
  background-color: @kit_surface;
  border: 1px solid @kit_border;
  border-radius: 10px;
}}

.kit-window list.kit-list-card row,
.kit-window listbox.kit-list-card row {{
  background-color: @kit_surface;
  background-image: none;
  color: @kit_text;
  border-bottom: 1px solid alpha(@kit_border, 0.65);
  padding: 8px 12px;
}}

.kit-window list.kit-list-card row:last-child,
.kit-window listbox.kit-list-card row:last-child {{
  border-bottom: none;
}}

.kit-window list.kit-list-card row:hover,
.kit-window listbox.kit-list-card row:hover {{
  background-color: @kit_hover;
  background-image: none;
}}

.kit-window list.kit-list-card row:selected,
.kit-window list.kit-list-card row:selected:focus,
.kit-window list.kit-list-card row:selected:hover,
.kit-window list.kit-list-card row:selected:backdrop,
.kit-window listbox.kit-list-card row:selected,
.kit-window listbox.kit-list-card row:selected:focus,
.kit-window listbox.kit-list-card row:selected:hover,
.kit-window listbox.kit-list-card row:selected:backdrop {{
  background-color: @kit_selection;
  background-image: none;
  color: @kit_text;
}}

.kit-window list.kit-list-card row:selected label:not(.kit-badge):not(.dim-label),
.kit-window list.kit-list-card row:selected:backdrop label:not(.kit-badge):not(.dim-label),
.kit-window listbox.kit-list-card row:selected label:not(.kit-badge):not(.dim-label),
.kit-window listbox.kit-list-card row:selected:backdrop label:not(.kit-badge):not(.dim-label) {{
  color: @kit_text;
}}

.kit-window list.kit-list-card row:selected label.dim-label,
.kit-window list.kit-list-card row:selected:backdrop label.dim-label,
.kit-window listbox.kit-list-card row:selected label.dim-label,
.kit-window listbox.kit-list-card row:selected:backdrop label.dim-label {{
  color: @kit_muted;
  opacity: 1.0;
}}

.kit-window button:focus,
.kit-window combobox button.combo:focus,
.kit-window checkbutton:focus,
.kit-window row:focus {{
  outline: 2px solid @kit_focus;
  outline-offset: 2px;
}}

.kit-badge-success {{
  background-color: alpha(@kit_success, 0.16);
  color: @kit_success;
  border-radius: 4px;
  padding: 2px 8px;
  font-weight: 600;
  font-size: {caption_pt}pt;
}}

.kit-badge-muted {{
  background-color: alpha(@kit_muted, 0.14);
  color: @kit_muted;
  border-radius: 4px;
  padding: 2px 8px;
  font-weight: 600;
  font-size: {caption_pt}pt;
}}

.kit-window .success,
.kit-window .kit-status-label.kit-status-success,
.kit-window .kit-status-success .kit-status-icon {{
  color: @kit_success;
  font-weight: 600;
}}

.kit-window .kit-info,
.kit-window .kit-status-label.kit-status-info,
.kit-window .kit-status-info .kit-status-icon {{
  color: @kit_accent;
  font-weight: 600;
}}

.kit-window .kit-warning,
.kit-window .kit-status-label.kit-status-warning,
.kit-window .kit-status-warning .kit-status-icon {{
  color: @kit_warning;
  font-weight: 600;
}}

.kit-window .kit-error,
.kit-window .kit-status-label.kit-status-error,
.kit-window .kit-status-error .kit-status-icon {{
  color: @kit_error;
  font-weight: 600;
}}

.kit-window .kit-inline-banner {{
  border-radius: 10px;
  padding: 12px 16px;
}}

.kit-window .kit-inline-banner.kit-status-info {{
  background-color: alpha(@kit_accent, 0.10);
  border: 1px solid alpha(@kit_accent, 0.35);
}}

.kit-window .kit-inline-banner.kit-status-success {{
  background-color: alpha(@kit_success, 0.10);
  border: 1px solid alpha(@kit_success, 0.35);
}}

.kit-window .kit-inline-banner.kit-status-warning {{
  background-color: alpha(@kit_warning, 0.12);
  border: 1px solid alpha(@kit_warning, 0.38);
}}

.kit-window .kit-inline-banner.kit-status-error {{
  background-color: alpha(@kit_error, 0.10);
  border: 1px solid alpha(@kit_error, 0.35);
}}
"""
