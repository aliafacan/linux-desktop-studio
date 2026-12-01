#!/usr/bin/env python3
"""Uygulama giriş noktası."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

_VENDOR_DIR = Path(__file__).resolve().parent / "vendor"
if _VENDOR_DIR.is_dir():
    try:
        import zorin_ui  # noqa: F401
    except ImportError:
        sys.path.insert(0, str(_VENDOR_DIR))

from backend import BackendError, IconSettingsBackend
from constants import APP_ICON_NAME, APP_VERSION
from desktop_layouts import DesktopLayoutService, LayoutError
from desktop_watcher import DesktopWatcher
from i18n import t, translate_backend_message
from layout_store import LayoutStore
from preferences import PreferencesStore


def show_error_dialog(language: str, message: str) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk  # pyright: ignore[reportMissingModuleSource]

    dialog = Gtk.MessageDialog(
        transient_for=None,
        flags=0,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text=t(language, "app_title"),
    )
    dialog.format_secondary_text(translate_backend_message(language, message))
    dialog.run()
    dialog.destroy()


def restore_startup_layout(preferences_store: PreferencesStore) -> int:
    preferences = preferences_store.load()
    if not preferences.startup_layout_key:
        return 0

    record = LayoutStore().get_layout(preferences.startup_layout_key)
    if record is None:
        return 0

    try:
        DesktopLayoutService().restore_layout(record.layout)
    except LayoutError:
        return 1
    return 0


def watch_desktop(preferences_store: PreferencesStore) -> int:
    """Arka planda masaüstünü izler; startup_layout_key varsa değişikliklerde uygular."""
    import gi

    gi.require_version("GLib", "2.0")
    from gi.repository import GLib  # pyright: ignore[reportMissingModuleSource]

    watcher = DesktopWatcher(preferences_store)
    watcher.start()

    loop = GLib.MainLoop()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        watcher.stop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--restore-startup-layout", action="store_true")
    parser.add_argument("--watch-desktop", action="store_true")
    parser.add_argument("--page", default="overview")
    parser.add_argument("--integration-capabilities", action="store_true")
    args, _unknown = parser.parse_known_args()

    if args.integration_capabilities:
        print(
            json.dumps(
                {
                    "app": "zorin-desktop-studio",
                    "version": APP_VERSION,
                    "contract_version": 1,
                    "capabilities": [
                        "icon-settings",
                        "desktop-launchers",
                        "desktop-layouts",
                        "startup-manager",
                        "systemd-user-services",
                        "diagnostics",
                        "workspace-profiles",
                        "inventory-export",
                    ],
                    "profile_schema": 1,
                    "inventory_schema": 1,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    preferences_store = PreferencesStore()
    preferences = preferences_store.load()
    if args.restore_startup_layout:
        return restore_startup_layout(preferences_store)
    if args.watch_desktop:
        return watch_desktop(preferences_store)

    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk  # pyright: ignore[reportMissingModuleSource]
    from ui import IconSettingsWindow

    Gtk.Window.set_default_icon_name(APP_ICON_NAME)

    backend = None
    backend_error = ""
    try:
        backend = IconSettingsBackend()
    except BackendError as exc:
        backend_error = str(exc)

    window = IconSettingsWindow(
        backend,
        preferences_store,
        backend_error=backend_error,
        initial_page=args.page,
    )
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
