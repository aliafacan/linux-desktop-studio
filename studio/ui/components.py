"""Shared Desktop Studio GTK3 UI helpers built on Zorin UI Kit classes."""

from __future__ import annotations

from collections.abc import Callable
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from zorin_ui.gtk3 import resolve_symbolic_icon


def status_badge(text: str, role: str = "info") -> Gtk.Label:
    """Create a compact semantic status badge using Zorin UI Kit tokens."""
    lbl = Gtk.Label(label=text)
    ctx = lbl.get_style_context()
    ctx.add_class("kit-badge")
    if role in {"success", "warning", "error"}:
        ctx.add_class(f"kit-badge-{role}")
    lbl.set_valign(Gtk.Align.CENTER)
    return lbl


def metric_card(title: str, value: str, *, icon_name: str = "dialog-information-symbolic", on_click: Callable[[], None] | None = None) -> Gtk.Box:
    """Create a balanced dashboard metric card."""
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    card.get_style_context().add_class("kit-card")
    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.MENU)
    top.pack_start(icon, False, False, 0)
    t_lbl = Gtk.Label(label=title, xalign=0)
    t_lbl.set_ellipsize(Pango.EllipsizeMode.END)
    t_lbl.get_style_context().add_class("dim-label")
    top.pack_start(t_lbl, True, True, 0)
    card.pack_start(top, False, False, 0)

    v_lbl = Gtk.Label(label=value, xalign=0)
    v_lbl.get_style_context().add_class("kit-metric-value")
    card.pack_start(v_lbl, False, False, 0)

    if on_click is not None:
        btn = Gtk.Button(label="→")
        btn.get_style_context().add_class("flat")
        btn.set_halign(Gtk.Align.END)
        btn.connect("clicked", lambda _b: on_click())
        card.pack_start(btn, False, False, 0)
    return card


def responsive_flowbox(*, spacing: int = 6, max_per_line: int = 8) -> Gtk.FlowBox:
    """Create a wrapping FlowBox for filter chips and toolbar actions at 800x600."""
    fb = Gtk.FlowBox()
    fb.set_selection_mode(Gtk.SelectionMode.NONE)
    fb.set_column_spacing(spacing)
    fb.set_row_spacing(spacing)
    fb.set_max_children_per_line(max_per_line)
    fb.set_homogeneous(False)
    return fb
