#!/usr/bin/env python3
"""Capture the footer Settings dialog without adding it to navigation."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from preferences import AppPreferences, PreferencesStore
from ui import IconSettingsWindow

parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("language", choices=("tr", "en"))
parser.add_argument("theme", choices=("light", "dark"))
parser.add_argument("width", type=int, default=1366)
parser.add_argument("height", type=int, default=768)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)

store = PreferencesStore()
store.save(AppPreferences(language=args.language, theme=args.theme, scale="100"))
window = IconSettingsWindow(None, store)
window.set_title("Desktop Studio")
window.resize(args.width, args.height)
window.show_all()
started = time.monotonic()
captured = False


def capture_dialog() -> bool:
    global captured
    dialogs = [w for w in Gtk.Window.list_toplevels() if w is not window and w.get_visible()]
    if not dialogs:
        if time.monotonic() - started > 10:
            window.destroy()
            Gtk.main_quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE
    dialog = dialogs[-1]
    native = dialog.get_window()
    if native is None:
        return GLib.SOURCE_CONTINUE
    native.process_updates(True)
    origin = native.get_origin()
    root = Gdk.get_default_root_window()
    width, height = native.get_width(), native.get_height()
    pixbuf = Gdk.pixbuf_get_from_window(root, origin[-2], origin[-1], width, height)
    if pixbuf is None:
        return GLib.SOURCE_CONTINUE
    path = args.output / "settings_dialog.png"
    pixbuf.savev(str(path), "png", [], [])
    path.with_suffix(".json").write_text(json.dumps({
        "image": str(path), "route": "settings_dialog", "language": args.language,
        "theme": args.theme, "target_window": {"width": args.width, "height": args.height},
        "actual_window": {"width": width, "height": height}, "root": {"width": root.get_width(), "height": root.get_height()},
        "content_allocation": {"width": dialog.get_allocated_width(), "height": dialog.get_allocated_height()},
        "readiness": "mapped settings dialog", "loading": False, "fixture": False,
        "data_source": "isolated session / host data",
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    captured = True
    if hasattr(dialog, "response"):
        dialog.response(Gtk.ResponseType.CANCEL)
    GLib.idle_add(window.destroy)
    GLib.idle_add(Gtk.main_quit)
    return GLib.SOURCE_REMOVE


def open_dialog() -> bool:
    window.on_open_settings(None)
    return GLib.SOURCE_REMOVE


GLib.timeout_add(250, open_dialog)
GLib.timeout_add(300, capture_dialog)
Gtk.main()
if not captured:
    raise SystemExit("settings dialog capture timed out")
