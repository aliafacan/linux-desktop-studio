"""Desktop Studio styles layered over the vendored GTK3 base theme."""

from __future__ import annotations

from .tokens import TYPE_ROLES, css_variables


def build_local_css(mode: str, scale: float) -> str:
    pt = lambda role: round(TYPE_ROLES[role] * scale, 2)
    return f"""
{css_variables(mode)}
/*
 * The vendored UI Kit remains the implementation layer, but its semantic
 * names must resolve to Desktop Studio's palette.  Keeping this alias block
 * next to the local tokens prevents a second, competing colour system from
 * leaking through kit-card, native controls, or legacy page surfaces.
 */
@define-color kit_bg @ds_background;
@define-color kit_surface @ds_surface;
@define-color kit_raised @ds_raised;
@define-color kit_sidebar @ds_sidebar;
@define-color kit_selection @ds_selected;
@define-color kit_hover @ds_raised;
@define-color kit_text @ds_text;
@define-color kit_muted @ds_secondary;
@define-color kit_border @ds_border;
@define-color kit_accent @ds_accent;
@define-color kit_on_accent @ds_on_accent;
@define-color kit_knob @ds_knob;
@define-color kit_focus @ds_accent;
@define-color kit_success @ds_success;
@define-color kit_warning @ds_warning;
@define-color kit_error @ds_danger;
.kit-window {{ background-color: @ds_background; color: @ds_text; }}
.kit-window .ds-main-area {{ background-color: @ds_background; }}
.kit-window .ds-page-viewport {{ background-color: @ds_background; }}
.kit-window .ds-page-viewport > viewport {{ background-color: @ds_background; }}
.kit-window .ds-page-viewport viewport {{ background-color: @ds_background; }}
.kit-window .ds-page-viewport-surface {{ background-color: @ds_background; }}
.kit-window scrolledwindow, .kit-window viewport, .kit-window stack {{ background-color: @ds_background; }}
.kit-window .kit-sidebar {{ background-color: @ds_sidebar; border-color: @ds_border; padding: 12px 8px; }}
.kit-window .kit-sidebar scrolledwindow,
.kit-window .kit-sidebar scrolledwindow viewport,
.kit-window .kit-sidebar .ds-sidebar-navigation {{ background-color: @ds_sidebar; }}
.kit-window headerbar.kit-headerbar {{ background-color: @ds_sidebar; border-bottom: 1px solid @ds_border; color: @ds_text; }}
.kit-window headerbar.kit-headerbar label {{ color: @ds_text; }}
.kit-window headerbar.kit-headerbar button.titlebutton {{ background-color: @ds_surface; color: @ds_text; border-color: @ds_border; }}
.kit-window notebook > header {{ background-color: transparent; border: 0; padding: 0; }}
.kit-window notebook > header tabs {{ background-color: transparent; border: 0; padding: 0; }}
.kit-window notebook > header tab {{ background-color: transparent; color: @ds_secondary; border-color: transparent; }}
.kit-window notebook > header tab:checked {{ background-color: @ds_selected; color: @ds_text; border-color: @ds_accent; }}
.kit-window notebook.ds-extensions-notebook > header tab {{ padding: 4px 8px; min-height: 28px; }}
.kit-window notebook.ds-extensions-notebook .studio-search-surface {{ background-color: @ds_surface; border-color: @ds_border; padding: 4px; margin-bottom: 0; }}
.kit-window button:not(.titlebutton):not(.kit-nav-btn):not(.kit-logo-button):not(.suggested-action):not(.destructive-action):not(.ds-action-tile) {{ background-color: @ds_surface; color: @ds_text; border-color: @ds_border; }}
.kit-window button.suggested-action {{ background-color: @ds_accent; color: @ds_on_accent; border-color: @ds_accent; }}
.kit-window button.suggested-action,
.kit-window button.destructive-action,
.kit-window button.ds-action-tile,
.kit-window button:not(.titlebutton):not(.kit-nav-btn):not(.kit-logo-button):not(.ds-action-tile) {{ min-height: 36px; border-radius: 8px; }}
.kit-window button.destructive-action {{ background-color: @ds_danger; color: @ds_on_accent; border-color: @ds_danger; }}
.kit-window button.filter-chip:checked {{ background-color: @ds_selected; color: @ds_text; border-color: @ds_accent; }}
.kit-window .kit-content {{ background-color: @ds_background; padding: 14px 20px; }}
.kit-window .kit-sidebar button.kit-nav-btn {{ min-height: {round(26*scale)}px; padding: 5px 10px; border-radius: 8px; }}
.kit-window .kit-sidebar button.kit-nav-btn:checked {{ background-color: @ds_selected; border-color: transparent; }}
.kit-window .kit-sidebar.kit-sidebar-compact {{ padding: 5px 4px; }}
.kit-window .kit-sidebar.kit-sidebar-compact button.kit-logo-button,
.kit-window .kit-sidebar.kit-sidebar-compact button.kit-nav-btn {{ padding: 5px 4px; min-width: 28px; }}
.kit-window .ds-page-title {{ color: @ds_text; font-size: {pt('page_title')}pt; font-weight: 700; }}
.kit-window .ds-metric-value {{ color: @ds_text; font-size: {pt('metric')}pt; font-weight: 700; }}
.kit-window .ds-hardware-value {{ color: @ds_text; font-size: {pt('body')}pt; font-weight: 600; }}
.kit-window .ds-card-title {{ color: @ds_text; font-size: {pt('card_title')}pt; font-weight: 600; }}
.kit-window .ds-section-title {{ color: @ds_text; font-size: {pt('section')}pt; font-weight: 600; }}
.kit-window .ds-secondary-text {{ color: @ds_secondary; font-size: {pt('secondary')}pt; }}
.kit-window .ds-technical-text {{ color: @ds_muted; font-size: {pt('technical')}pt; }}
.kit-window .ds-surface {{ background-color: @ds_surface; border: 1px solid @ds_border; border-radius: 12px; }}
.kit-window .ds-raised {{ background-color: @ds_raised; border-radius: 10px; }}
.kit-window .ds-metric-card {{ background-color: @ds_surface; border: 1px solid @ds_border; border-radius: 12px; padding: {round(14*scale)}px; }}
.kit-window .ds-selectable-card {{ background-color: @ds_surface; border: 1px solid @ds_border; border-radius: 10px; padding: 8px; }}
.kit-window .ds-selectable-card.selected {{ background-color: @ds_selected; border: 2px solid @ds_accent; padding: 7px; }}
.kit-window button.ds-selectable-card {{ background-color: @ds_surface; background-image: none; border: 1px solid @ds_border; }}
.kit-window button.ds-selectable-card:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action) {{ background-color: @ds_surface; background-image: none; border: 1px solid @ds_border; }}
.kit-window button.ds-selectable-card.selected {{ background-color: @ds_selected; background-image: none; border: 2px solid @ds_accent; }}
.kit-window button.ds-selectable-card.selected:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action) {{ background-color: @ds_selected; background-image: none; border: 2px solid @ds_accent; }}
.kit-window button.ds-action-tile {{ background-color: @ds_surface; background-image: none; border: 1px solid @ds_border; border-radius: 12px; padding: 0; box-shadow: none; }}
.kit-window button.ds-action-tile:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action) {{ background-color: @ds_surface; background-image: none; border: 1px solid @ds_border; padding: 0; }}
.kit-window button.ds-action-tile {{ min-height: {round(52*scale)}px; }}
.kit-window button.ds-action-tile:hover {{ background-color: @ds_raised; border-color: @ds_accent; }}
.kit-window button.ds-action-tile:hover:not(.titlebutton):not(.kit-logo-button):not(.kit-nav-btn):not(.suggested-action):not(.destructive-action) {{ background-color: @ds_raised; border-color: @ds_accent; }}
.kit-window .ds-management-row {{ padding: {round(6*scale)}px {round(10*scale)}px; border-bottom: 1px solid @ds_border; }}
.kit-window .ds-settings-group {{ background-color: @ds_surface; border: 1px solid @ds_border; border-radius: 10px; padding: {round(8*scale)}px {round(12*scale)}px; }}
.kit-window .ds-settings-row {{ min-height: {round(40*scale)}px; padding: {round(4*scale)}px 0; border-bottom: 1px solid @ds_border; }}
.kit-window .ds-settings-row:last-child {{ border-bottom: 0; }}
.kit-window listbox.kit-list-card {{ background-color: transparent; border: 0; border-radius: 0; }}
.kit-window listbox.kit-list-card row.ds-management-row {{ background-color: transparent; background-image: none; border: 0; border-bottom: 1px solid @ds_border; border-radius: 0; color: @ds_text; padding: {round(6*scale)}px {round(10*scale)}px; }}
.kit-window listbox.kit-list-card row.ds-management-row:selected,
.kit-window listbox.kit-list-card row.ds-management-row:selected:focus,
.kit-window listbox.kit-list-card row.ds-management-row:selected:backdrop {{ background-color: @ds_selected; background-image: none; color: @ds_text; }}
.kit-window .ds-management-row:selected {{ background-color: @ds_selected; color: @ds_text; }}
.kit-window listbox row.ds-management-row:selected,
.kit-window listbox row.ds-management-row:selected:focus,
.kit-window listbox row.ds-management-row:selected:backdrop {{ background-color: @ds_selected; color: @ds_text; }}
.kit-window listbox row.ds-management-row:selected label,
.kit-window listbox row.ds-management-row:selected:backdrop label {{ color: @ds_text; }}
.kit-window list row.ds-management-row:selected,
.kit-window list row.ds-management-row:selected:focus,
.kit-window list row.ds-management-row:selected:backdrop {{ background-color: @ds_selected; color: @ds_text; }}
.kit-window list row.ds-management-row:selected label,
.kit-window list row.ds-management-row:selected:backdrop label {{ color: @ds_text; }}
.kit-window list row.ds-management-row:selected label.ds-card-title,
.kit-window list row.ds-management-row:selected label.ds-secondary-text,
.kit-window list row.ds-management-row:selected label.ds-technical-text {{ color: @ds_text; }}
.kit-window .ds-status-success {{ color: @ds_success; }}
.kit-window .ds-status-warning {{ color: @ds_warning; }}
.kit-window .ds-status-danger {{ color: @ds_danger; }}
.kit-window .ds-icon {{ color: @ds_accent; }}
.kit-window progressbar trough {{ background-color: alpha(@ds_text, 0.12); border: 0; border-radius: 5px; min-height: 7px; }}
.kit-window progressbar progress {{ background-color: @ds_accent; background-image: none; border: 0; border-radius: 5px; min-height: 7px; }}
.kit-window entry, .kit-window searchentry, .kit-window combobox button.combo {{ background-color: @ds_surface; color: @ds_text; border-color: @ds_border; border-radius: 8px; min-height: 36px; }}
.kit-window entry:focus, .kit-window searchentry:focus, .kit-window combobox button.combo:focus {{ border-color: @ds_accent; box-shadow: none; }}
.kit-window spinbutton.horizontal {{ background-color: @ds_surface; color: @ds_text; border: 1px solid @ds_border; border-radius: 8px; min-height: 36px; padding: 0; box-shadow: none; }}
.kit-window spinbutton.horizontal:focus, .kit-window spinbutton.horizontal:focus-within {{ border-color: @ds_accent; box-shadow: none; }}
.kit-window spinbutton.horizontal:disabled {{ opacity: 0.55; }}
.kit-window spinbutton.horizontal > entry,
.kit-window spinbutton.horizontal > entry:focus {{ background-color: transparent; background-image: none; border: 0; border-radius: 0; box-shadow: none; min-height: 34px; padding: 0 8px; color: @ds_text; }}
.kit-window spinbutton.horizontal > button.down,
.kit-window spinbutton.horizontal > button.up {{ background-color: transparent; background-image: none; border: 0; border-left: 1px solid @ds_border; border-radius: 0; box-shadow: none; min-height: 34px; min-width: 30px; padding: 0 6px; color: @ds_text; }}
.kit-window spinbutton.horizontal > button.up {{ border-radius: 0 7px 7px 0; }}
.kit-window spinbutton.horizontal > button.down:hover,
.kit-window spinbutton.horizontal > button.up:hover {{ background-color: @ds_raised; }}
.kit-window button.ds-overflow-btn {{ background-color: transparent; background-image: none; border-color: transparent; min-height: 32px; min-width: 32px; padding: 4px; border-radius: 8px; }}
.kit-window button.ds-overflow-btn:hover,
.kit-window button.ds-overflow-btn:checked {{ background-color: @ds_raised; border-color: @ds_border; }}
.kit-window entry placeholder, .kit-window searchentry placeholder {{ color: @ds_muted; opacity: 1; }}
.kit-window switch {{ background-color: @ds_border; border: 1px solid @ds_border; border-radius: 14px; min-width: 46px; min-height: 26px; padding: 1px; }}
.kit-window switch:checked {{ background-color: @ds_accent; border-color: @ds_accent; }}
.kit-window switch slider {{ background-color: @ds_knob; border: 1px solid @ds_border; border-radius: 50%; min-width: 22px; min-height: 22px; }}
.kit-window scale trough {{ background-color: alpha(@ds_text, 0.16); background-image: none; border: 0; border-radius: 4px; min-height: 6px; }}
.kit-window scale highlight {{ background-color: @ds_accent; background-image: none; border: 0; border-radius: 4px; }}
.kit-window scale slider {{ background-color: @ds_knob; background-image: none; border: 2px solid @ds_accent; border-radius: 50%; box-shadow: none; min-width: 16px; min-height: 16px; }}
.kit-window scale marks, .kit-window scale indicator {{ color: @ds_muted; }}
.kit-window checkbutton check, .kit-window radiobutton radio {{ background-color: @ds_surface; border: 1px solid @ds_border; }}
.kit-window checkbutton check:checked, .kit-window radiobutton radio:checked {{ background-color: @ds_accent; border-color: @ds_accent; color: @ds_on_accent; }}
.kit-window listbox, .kit-window list, .kit-window flowbox, .kit-window treeview, .kit-window treeview.view {{ color: @ds_text; }}
.kit-window popover, .kit-window menu, .kit-window tooltip {{ background-color: @ds_surface; color: @ds_text; border-color: @ds_border; }}
.kit-window popover.background,
popover.ds-popover,
popover.ds-popover.background {{ background-color: @ds_surface; background-image: none; color: @ds_text; border: 1px solid @ds_border; border-radius: 10px; box-shadow: 0 6px 18px alpha(#000000, 0.22); }}
popover.ds-popover > box {{ background-color: transparent; padding: 4px; }}
popover.ds-popover separator {{ background-color: @ds_border; min-height: 1px; margin: 4px 2px; }}
popover.ds-popover modelbutton,
popover.ds-popover button.ds-menu-item {{ background-color: transparent; background-image: none; border: 0; border-radius: 6px; color: @ds_text; min-height: 30px; padding: 4px 10px; box-shadow: none; }}
popover.ds-popover modelbutton label,
popover.ds-popover button.ds-menu-item label {{ color: @ds_text; }}
popover.ds-popover modelbutton:hover,
popover.ds-popover modelbutton:focus,
popover.ds-popover button.ds-menu-item:hover,
popover.ds-popover button.ds-menu-item:focus {{ background-color: @ds_selected; background-image: none; color: @ds_text; }}
popover.ds-popover modelbutton:active,
popover.ds-popover button.ds-menu-item:active {{ background-color: alpha(@ds_accent, 0.28); color: @ds_text; }}
popover.ds-popover modelbutton:disabled,
popover.ds-popover button.ds-menu-item:disabled,
popover.ds-popover modelbutton:disabled label,
popover.ds-popover button.ds-menu-item:disabled label {{ color: @ds_muted; opacity: 0.65; }}
popover.ds-popover button.ds-menu-item.ds-status-danger label,
popover.ds-popover modelbutton.ds-status-danger label {{ color: @ds_danger; }}
.kit-window menu {{ background-color: @ds_surface; background-image: none; border: 1px solid @ds_border; color: @ds_text; padding: 4px; }}
.kit-window menu menuitem {{ background-color: transparent; color: @ds_text; padding: 5px 10px; border-radius: 6px; }}
.kit-window menu menuitem:hover {{ background-color: @ds_selected; color: @ds_text; }}
.kit-window menu menuitem:disabled {{ color: @ds_muted; opacity: 0.65; }}
.kit-window .ds-toast {{ background-color: @ds_surface; color: @ds_text; border: 1px solid @ds_border; border-left: 4px solid @ds_accent; border-radius: 10px; padding: 8px 12px; box-shadow: 0 6px 18px alpha(#000000, 0.22); }}
.kit-window .ds-toast-success {{ border-left-color: @ds_success; }}
.kit-window .ds-toast-warning {{ border-left-color: @ds_warning; }}
.kit-window .ds-toast-error,
.kit-window .ds-toast-critical {{ border-left-color: @ds_danger; }}
.kit-window .ds-toast-text {{ color: @ds_text; font-size: {pt('secondary')}pt; }}
.kit-window button.ds-toast-action {{ min-height: 28px; padding: 2px 10px; border-radius: 6px; background-color: @ds_raised; color: @ds_accent; border: 1px solid @ds_border; }}
.kit-window button.ds-toast-close {{ min-height: 24px; min-width: 24px; padding: 2px; border-radius: 6px; background-color: transparent; border: 0; color: @ds_secondary; }}
.kit-window button.ds-toast-close:hover {{ background-color: @ds_raised; color: @ds_text; }}
.kit-window .ds-mgmt-header {{ background-color: @ds_raised; border-bottom: 1px solid @ds_border; padding: 6px 12px; }}
.kit-window .ds-mgmt-header label {{ color: @ds_secondary; font-size: {pt('secondary')}pt; font-weight: 600; }}
.kit-window .ds-page-header {{ margin-bottom: {round(4*scale)}px; }}
.kit-window .ds-chart {{ background-color: @ds_surface; color: @ds_accent; border-radius: 10px; }}
.kit-window .ds-device-name {{ color: @ds_text; font-size: {round(16*scale, 2)}pt; font-weight: 600; }}
.kit-window list.ds-drive-list {{ background-color: @ds_surface; border: 1px solid @ds_border; border-radius: 10px; }}
.kit-window list.ds-drive-list row {{ background-color: transparent; border-bottom: 1px solid @ds_border; padding: 8px 12px; }}
.kit-window list.ds-drive-list row:last-child {{ border-bottom: none; }}
.kit-window list.ds-drive-list row:hover {{ background-color: @ds_raised; }}
.kit-window .ds-selected-drive {{ background-color: @ds_selected; border-color: @ds_accent; }}
.kit-window button:focus, .kit-window row:focus {{ outline: 2px solid @ds_accent; outline-offset: 1px; }}
.kit-window paned > separator {{ background-color: @ds_border; background-image: none; min-width: 1px; min-height: 1px; }}
"""
