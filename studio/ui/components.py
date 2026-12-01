"""Shared Desktop Studio GTK3 UI helpers built on Zorin UI Kit classes."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango


def compact_button(label: str, icon_name: str | None = None, *, tooltip: str = "") -> Gtk.Button:
    """Natural-width GTK action button, optionally with a symbolic icon."""
    button = Gtk.Button(label=label)
    button.set_halign(Gtk.Align.START)
    if icon_name:
        button.set_image(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON))
        button.set_always_show_image(True)
    if tooltip:
        button.set_tooltip_text(tooltip)
    # Icon-only controls still need a spoken name for keyboard and assistive
    # technology users.  Callers can override this with a more specific
    # tooltip/accessible name when the page has one.
    if not label and tooltip:
        button.get_accessible().set_name(tooltip)
    return button


def compact_toolbar(*widgets: Gtk.Widget) -> Gtk.Box:
    """A left-aligned toolbar for compact page actions."""
    toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    toolbar.set_halign(Gtk.Align.START)
    toolbar.get_style_context().add_class("studio-toolbar")
    for widget in widgets:
        widget.set_valign(Gtk.Align.CENTER)
        toolbar.pack_start(widget, False, False, 0)
    return toolbar


def status_badge(text: str, role: str = "info") -> Gtk.Label:
    """Create a compact semantic status badge using Zorin UI Kit tokens."""
    lbl = Gtk.Label(label=text)
    ctx = lbl.get_style_context()
    ctx.add_class("kit-badge")
    role_norm = {"danger": "error", "muted": "neutral"}.get(role, role)
    if role_norm in {"success", "warning", "error", "neutral", "info"}:
        ctx.add_class(f"kit-badge-{role_norm}")
    lbl.set_valign(Gtk.Align.CENTER)
    lbl.set_tooltip_text(text)
    lbl.get_accessible().set_name(text)
    return lbl


def responsive_flowbox(*, spacing: int = 6, max_per_line: int = 8) -> Gtk.FlowBox:
    """Create a wrapping FlowBox for filter chips and toolbar actions at 800x600."""
    fb = Gtk.FlowBox()
    fb.set_selection_mode(Gtk.SelectionMode.NONE)
    fb.set_column_spacing(spacing)
    fb.set_row_spacing(spacing)
    fb.set_max_children_per_line(max_per_line)
    fb.set_homogeneous(False)
    return fb


def section_title(text: str) -> Gtk.Label:
    title = Gtk.Label(label=text, xalign=0, wrap=True)
    title.get_style_context().add_class("kit-section-title")
    title.set_margin_top(4)
    title.set_margin_bottom(2)
    return title


def settings_group() -> Gtk.Box:
    group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    group.get_style_context().add_class("studio-settings-group")
    return group


def setting_row(title: str, control: Gtk.Widget, description: str = "") -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    row.get_style_context().add_class("studio-setting-row")

    labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    labels.set_valign(Gtk.Align.CENTER)
    label = Gtk.Label.new_with_mnemonic(title)
    label.set_xalign(0)
    label.set_line_wrap(True)
    label.set_mnemonic_widget(control)
    labels.pack_start(label, False, False, 0)
    if description:
        detail = Gtk.Label(label=description, xalign=0, wrap=True)
        detail.get_style_context().add_class("dim-label")
        labels.pack_start(detail, False, False, 0)
    control.set_valign(Gtk.Align.CENTER)
    if control.get_can_focus():
        control.get_accessible().set_name(label.get_text())
    row.pack_start(labels, True, True, 0)
    row.pack_end(control, False, False, 0)
    return row


def detail_panel() -> Gtk.Box:
    """Quiet surface for the selected item's useful details and actions."""
    panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    panel.get_style_context().add_class("studio-detail-panel")
    return panel


def information_row(title: str, value: str) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    row.get_style_context().add_class("studio-information-row")
    label = Gtk.Label(label=title, xalign=0, wrap=True)
    label.get_style_context().add_class("dim-label")
    value_label = Gtk.Label(label=value, xalign=1, wrap=True, selectable=True)
    value_label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    row.pack_start(label, False, False, 0)
    row.pack_end(value_label, True, True, 0)
    return row
