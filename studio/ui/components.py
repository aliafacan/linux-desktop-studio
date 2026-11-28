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
    role_norm = {"danger": "error", "muted": "neutral"}.get(role, role)
    if role_norm in {"success", "warning", "error", "neutral", "info"}:
        ctx.add_class(f"kit-badge-{role_norm}")
    lbl.set_valign(Gtk.Align.CENTER)
    return lbl


def metric_card(
    title: str,
    value: str,
    *,
    icon_name: str = "dialog-information-symbolic",
    on_click: Callable[[], None] | None = None,
) -> Gtk.Widget:
    """Create a clickable, balanced dashboard metric card."""
    btn = Gtk.Button()
    btn.get_style_context().add_class("kit-metric-card")
    btn.set_relief(Gtk.ReliefStyle.NONE)
    if on_click is not None:
        btn.connect("clicked", lambda _b: on_click())

    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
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
    btn.add(card)
    return btn


def responsive_flowbox(*, spacing: int = 6, max_per_line: int = 8) -> Gtk.FlowBox:
    """Create a wrapping FlowBox for filter chips and toolbar actions at 800x600."""
    fb = Gtk.FlowBox()
    fb.set_selection_mode(Gtk.SelectionMode.NONE)
    fb.set_column_spacing(spacing)
    fb.set_row_spacing(spacing)
    fb.set_max_children_per_line(max_per_line)
    fb.set_homogeneous(False)
    return fb
