"""Unified management list, column header, and context menu helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from .components import ContextActionMenu, _class


@dataclass(frozen=True)
class ManagementColumn:
    """Stable column geometry shared by management headers and rows."""

    title: str
    width: int = 0
    expand: bool = True
    visible_narrow: bool = True


class ManagementList(Gtk.Box):
    """Header plus list surface with one fixed column contract.

    Pages may still own row renderers and backend behavior; this component keeps
    header and rows on the same geometry instead of letting each row negotiate
    unrelated widths.
    """

    def __init__(self, columns: Iterable[ManagementColumn], list_widget: Gtk.Widget) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.columns = tuple(columns)
        self.header = ColumnHeader([(c.title, c.width, c.expand) for c in self.columns])
        self.list_widget = list_widget
        _class(self, "ds-management-list")
        self.pack_start(self.header, False, False, 0)
        self.pack_start(list_widget, True, True, 0)

    def set_titles(self, titles: list[str]) -> None:
        self.header.set_titles(titles)

    def set_narrow(self, narrow: bool) -> None:
        for child, column in zip(self.header._labels, self.columns):
            child.set_visible(not narrow or column.visible_narrow)

    @staticmethod
    def cell(widget: Gtk.Widget, width: int = 0, expand: bool = False) -> Gtk.Box:
        """Place a row value in the same fixed geometry as its header."""
        cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        if width > 0:
            cell.set_size_request(width, -1)
        cell.pack_start(widget, expand, expand, 0)
        return cell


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
