"""Unified management list, column header, and context menu helpers."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from .components import ContextActionMenu, _class


class ColumnHeader(Gtk.Box):
    """Aligned column header strip paired with a management Gtk.ListBox."""

    def __init__(self, columns: list[tuple[str, int, bool]]) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        _class(self, "ds-mgmt-header")
        self._labels: list[Gtk.Label] = []
        for title, width_px, expand in columns:
            lbl = Gtk.Label(label=title, xalign=0)
            if width_px > 0 and not expand:
                lbl.set_size_request(width_px, -1)
            self.pack_start(lbl, expand, expand, 0)
            self._labels.append(lbl)

    def set_titles(self, titles: list[str]) -> None:
        for lbl, title in zip(self._labels, titles):
            lbl.set_text(title)


def copy_to_clipboard(widget: Gtk.Widget, text: str) -> None:
    """Copy a technical identifier or command to the default clipboard."""
    display = widget.get_display() if widget is not None else Gdk.Display.get_default()
    if display is None:
        return
    clipboard = Gtk.Clipboard.get_default(display)
    if clipboard is not None:
        clipboard.set_text(text, -1)


def bind_row_context_menu(
    listbox: Gtk.ListBox,
    context_menu: ContextActionMenu,
    items_factory: Callable[[Gtk.ListBoxRow], list[tuple]],
) -> None:
    """Bind right-click and keyboard (Menu / Shift+F10) context menus to a Gtk.ListBox."""

    def on_button_press(_widget: Gtk.Widget, event: Gdk.EventButton) -> bool:
        if event.button != 3:
            return False
        row = listbox.get_row_at_y(int(event.y))
        if row is None:
            # Never open a menu for empty list space.
            return True
        listbox.select_row(row)
        items = items_factory(row)
        if items:
            bx, by = listbox.translate_coordinates(row, int(event.x), int(event.y)) or (int(event.x), int(event.y))
            context_menu.popup_for_widget(row, items, x=bx, y=by)
        return True

    def on_key_press(_widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        is_menu_key = event.keyval == Gdk.KEY_Menu
        is_shift_f10 = event.keyval == Gdk.KEY_F10 and bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if not (is_menu_key or is_shift_f10):
            return False
        row = listbox.get_selected_row()
        if row is None:
            return False
        items = items_factory(row)
        if items:
            context_menu.popup_for_widget(row, items)
        return True

    listbox.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
    listbox.connect("button-press-event", on_button_press)
    listbox.connect("key-press-event", on_key_press)
