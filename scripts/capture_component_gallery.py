#!/usr/bin/env python3
"""Capture the developer component gallery after GTK has settled."""

from __future__ import annotations

import argparse
from pathlib import Path

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from scripts.preview_ui_components import build_gallery


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("theme", choices=("dark", "light"))
    parser.add_argument("--width", type=int, default=1040)
    parser.add_argument("--height", type=int, default=760)
    parser.add_argument("--section", help="Scroll to one named gallery section (for individual component captures).")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    window = build_gallery(args.theme, "100")
    window.resize(args.width, args.height)
    window.show_all()

    def scroll_to_section() -> bool:
        if not args.section:
            return GLib.SOURCE_REMOVE
        outer = window.get_child()
        scroll = outer.get_children()[1] if outer is not None else None
        content = scroll.get_child() if scroll is not None else None
        if content is not None and hasattr(content, "get_child") and content.get_child() is not None:
            content = content.get_child()
        if content is None:
            return GLib.SOURCE_REMOVE
        target = next((item for item in content.get_children() if item.get_name() == args.section), None)
        if target is None:
            raise RuntimeError(f"unknown gallery section: {args.section}")
        scroll.get_vadjustment().set_value(max(0, target.get_allocation().y - 8))
        return GLib.SOURCE_REMOVE

    def capture() -> bool:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        native = window.get_window()
        if native is None or window.get_allocated_width() <= 0:
            GLib.timeout_add(80, capture)
            return GLib.SOURCE_REMOVE
        Gdk.Display.get_default().sync()
        origin = native.get_origin()
        root = Gdk.get_default_root_window()
        root_width, root_height = root.get_width(), root.get_height()
        window_width, window_height = native.get_width(), native.get_height()
        print(f"DISPLAY root={root_width}x{root_height} window={window_width}x{window_height} origin={origin[-2]}x{origin[-1]}")
        if origin[-2] < 0 or origin[-1] < 0 or origin[-2] + window_width > root_width or origin[-1] + window_height > root_height:
            raise RuntimeError("gallery window exceeds Xvfb root; use scripts/isolated_gtk.sh")
        pixbuf = Gdk.pixbuf_get_from_window(
            root, origin[-2], origin[-1], window_width, window_height,
        )
        if pixbuf is None:
            raise RuntimeError("gallery capture returned no pixels")
        pixbuf.savev(str(args.output), "png", [], [])
        window.destroy()
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(180, scroll_to_section)
    GLib.timeout_add(300, capture)
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
