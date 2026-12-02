#!/usr/bin/env python3
"""Developer-only gallery for Desktop Studio's GTK3 presentation layer.

This intentionally lives outside the application navigation.  It is a small,
deterministic surface for checking the shared theme in both colour modes.
"""

from __future__ import annotations

import argparse
import math
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from studio.ui.presentation import (
    ActionTile,
    HistoryChart,
    MetricCard,
    ManagementRow,
    SelectableDriveCard,
    StatusIndicator,
    StatusRow,
    StudioPageHeader,
    UsageRing,
)
from studio.ui.theme_bridge import apply_studio_theme


def _section(title: str, child: Gtk.Widget) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    slug = "gallery-" + "-".join(title.lower().replace("&", "and").split())
    box.set_name(slug)
    label = Gtk.Label(label=title, xalign=0)
    label.get_style_context().add_class("ds-section-title")
    box.pack_start(label, False, False, 0)
    box.pack_start(child, False, False, 0)
    return box


def _button_row() -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    for label, style in (("Normal", ""), ("Primary", "suggested-action"), ("Delete", "destructive-action")):
        button = Gtk.Button(label=label)
        if style:
            button.get_style_context().add_class(style)
        row.pack_start(button, False, False, 0)
    icon = Gtk.Button()
    image = Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
    icon.add(image)
    icon.set_tooltip_text("Refresh")
    icon.get_accessible().set_name("Refresh")
    row.pack_start(icon, False, False, 0)
    dialog_button = Gtk.Button(label="Dialog")
    dialog_button.set_tooltip_text("Open a confirmation dialog")
    dialog_button.connect("clicked", lambda _button: _show_dialog(dialog_button))
    row.pack_start(dialog_button, False, False, 0)
    return row


def _show_dialog(parent: Gtk.Widget) -> None:
    dialog = Gtk.MessageDialog(
        transient_for=parent.get_toplevel(), modal=True,
        message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK,
        text="Theme preview dialog",
    )
    dialog.format_secondary_text("Native dialog surfaces use the same semantic tokens.")
    dialog.connect("response", lambda current, _response: current.destroy())
    dialog.show()


def build_gallery(mode: str, scale: str) -> Gtk.Window:
    provider = Gtk.CssProvider()
    apply_studio_theme(provider, mode, scale)
    window = Gtk.Window(title="Desktop Studio · Component Gallery")
    window.set_default_size(1040, 760)
    window.get_style_context().add_class("kit-window")
    window.connect("destroy", Gtk.main_quit)

    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    outer.set_margin_start(24); outer.set_margin_end(24)
    outer.set_margin_top(20); outer.set_margin_bottom(24)
    header = StudioPageHeader("Component Gallery", "Shared GTK3 presentation components")
    outer.pack_start(header, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)

    content.pack_start(_section("Buttons and controls", _button_row()), False, False, 0)
    controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    search = Gtk.SearchEntry(placeholder_text="Search applications")
    search.set_hexpand(True)
    combo = Gtk.ComboBoxText(); combo.append_text("All sources"); combo.append_text("System"); combo.set_active(0)
    switch = Gtk.Switch(); switch.set_active(True); switch.set_tooltip_text("Enabled")
    check = Gtk.CheckButton(label="Include unavailable"); check.set_active(True)
    controls.pack_start(search, True, True, 0); controls.pack_start(combo, False, False, 0)
    controls.pack_start(switch, False, False, 0); controls.pack_start(check, False, False, 0)
    content.pack_start(_section("Entries, filters and native states", controls), False, False, 0)

    rows = Gtk.ListBox(); rows.get_style_context().add_class("kit-list-card")
    rows.set_selection_mode(Gtk.SelectionMode.SINGLE)
    rows.add(ManagementRow("GNOME Extensions", "Enabled · Compatible", "application-x-addon-symbolic"))
    rows.add(ManagementRow("Storage Health", "2 drives · Last measured today", "drive-harddisk-symbolic"))
    content.pack_start(_section("Management list", rows), False, False, 0)

    cards = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    for title, icon, value, detail, fraction in (
        ("CPU", "processor-symbolic", "31%", "8 cores · 16 threads", .31),
        ("Memory", "memory-symbolic", "5.8 GiB", "of 15.4 GiB", .38),
        ("Storage", "drive-harddisk-symbolic", "72%", "/ · ext4", .72),
    ):
        card = MetricCard(title, icon, value, detail, True)
        card.update(value, detail, fraction)
        cards.pack_start(card, True, True, 0)
    content.pack_start(_section("Metric cards", cards), False, False, 0)

    status = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    for value, label in (("success", "Healthy"), ("warning", "Needs attention"), ("danger", "Critical"), ("muted", "Not measured")):
        status.pack_start(StatusIndicator(value, label), False, False, 0)
    content.pack_start(_section("Status indicators", status), False, False, 0)

    drives = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    drives.pack_start(SelectableDriveCard("WD Blue SN580", "1 TB · NVMe", "Healthy · 42 °C", True), True, True, 0)
    drives.pack_start(SelectableDriveCard("Samsung SSD", "512 GB · SATA", "Not measured", False), True, True, 0)
    content.pack_start(_section("Selection cards", drives), False, False, 0)

    actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    actions.pack_start(ActionTile("Desktop settings", "Open preferences", "preferences-system-symbolic"), True, True, 0)
    actions.pack_start(ActionTile("Manage extensions", "Review installed add-ons", "application-x-addon-symbolic"), True, True, 0)
    content.pack_start(_section("Action tiles", actions), False, False, 0)

    now = time.time()
    points = [(now - 3600 * i, 40 + 5 * math.sin(i)) for i in range(5)][::-1]
    chart = HistoryChart(points, lambda value: f"{value:.0f} °C", accessible_name="Temperature history")
    chart.get_style_context().add_class("ds-chart")
    content.pack_start(_section("History chart", chart), False, False, 0)
    ring = UsageRing(96, "%96", 110); ring.get_style_context().add_class("ds-chart")
    content.pack_start(_section("Endurance indicator", ring), False, False, 0)

    scroll.add(content)
    outer.pack_start(scroll, True, True, 0)
    window.add(outer)
    return window


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--scale", default="100")
    args = parser.parse_args()
    window = build_gallery(args.theme, args.scale)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
