"""Read-only desktop wallpaper, ~/Desktop item discovery, and XDG Portal screenshot/screencast probes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import time
from typing import Callable
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib


@dataclass(frozen=True)
class DesktopItem:
    name: str
    icon_name: str
    is_dir: bool = False
    is_desktop_entry: bool = False


@dataclass(frozen=True)
class DesktopEnvironmentPreview:
    wallpaper_path: str | None
    desktop_items: tuple[DesktopItem, ...]
    monitors: tuple[dict, ...]
    screenshot_portal_available: bool
    screencast_portal_available: bool


def _resolve_uri_to_path(uri: str) -> str | None:
    if not uri:
        return None
    val = uri.strip().strip("'\"")
    if val.startswith("file://"):
        parsed = urlparse(val)
        p = unquote(parsed.path)
        return p if Path(p).is_file() else None
    if Path(val).is_file():
        return val
    return None


def _read_wallpaper_path() -> str | None:
    try:
        source = Gio.SettingsSchemaSource.get_default()
        if source is None or source.lookup("org.gnome.desktop.background", True) is None:
            return None
        bg = Gio.Settings.new("org.gnome.desktop.background")
        schema = bg.get_property("settings-schema")
        keys = set(schema.list_keys()) if schema is not None else set()
        for key in ("picture-uri-dark", "picture-uri"):
            if key in keys:
                resolved = _resolve_uri_to_path(bg.get_string(key))
                if resolved:
                    return resolved
    except Exception:
        return None
    return None


def _read_desktop_items(limit: int = 18) -> tuple[DesktopItem, ...]:
    desktop_dir_str = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
    desktop_dir = Path(desktop_dir_str) if desktop_dir_str else (Path.home() / "Desktop")
    if not desktop_dir.is_dir():
        return ()
    items: list[DesktopItem] = []
    try:
        entries = sorted(desktop_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.casefold()))
    except OSError:
        return ()

    for path in entries:
        if path.name.startswith("."):
            continue
        if path.suffix == ".desktop" and path.is_file():
            kf = GLib.KeyFile()
            try:
                kf.load_from_file(str(path), GLib.KeyFileFlags.NONE)
                name = kf.get_locale_string("Desktop Entry", "Name", None) or path.stem
                icon = kf.get_string("Desktop Entry", "Icon") if kf.has_key("Desktop Entry", "Icon") else "application-x-executable"
                items.append(DesktopItem(name=name, icon_name=icon or "application-x-executable", is_desktop_entry=True))
            except Exception:
                items.append(DesktopItem(name=path.stem, icon_name="application-x-executable", is_desktop_entry=True))
        elif path.is_dir():
            items.append(DesktopItem(name=path.name, icon_name="folder", is_dir=True))
        else:
            items.append(DesktopItem(name=path.name, icon_name="text-x-generic"))
        if len(items) >= limit:
            break
    return tuple(items)


def _read_monitors() -> tuple[dict, ...]:
    display = Gdk.Display.get_default()
    if display is None:
        return ({"index": 0, "name": "Primary", "width": 1920, "height": 1080, "scale_factor": 1},)
    count = display.get_n_monitors()
    monitors: list[dict] = []
    for idx in range(count):
        mon = display.get_monitor(idx)
        if mon is None:
            continue
        geom = mon.get_geometry()
        monitors.append({
            "index": idx,
            "name": mon.get_model() or f"Display {idx + 1}",
            "width": max(640, geom.width),
            "height": max(480, geom.height),
            "scale_factor": max(1, mon.get_scale_factor()),
        })
    return tuple(monitors) or ({"index": 0, "name": "Primary", "width": 1920, "height": 1080, "scale_factor": 1},)


def probe_portal_capabilities() -> tuple[bool, bool]:
    """Return (screenshot_portal_available, screencast_portal_available)."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        names_var = bus.call_sync(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "ListNames",
            None,
            GLib.VariantType("(as)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        )
        names = set(names_var.unpack()[0])
        if "org.freedesktop.portal.Desktop" not in names:
            return False, False
        introspect = bus.call_sync(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.DBus.Introspectable",
            "Introspect",
            None,
            GLib.VariantType("(s)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        ).unpack()[0]
        return (
            "org.freedesktop.portal.Screenshot" in introspect,
            "org.freedesktop.portal.ScreenCast" in introspect,
        )
    except Exception:
        return False, False


def collect_desktop_preview_context() -> DesktopEnvironmentPreview:
    """Gather real wallpaper, desktop files, monitors, and portal availability."""
    shot_ok, cast_ok = probe_portal_capabilities()
    return DesktopEnvironmentPreview(
        wallpaper_path=_read_wallpaper_path(),
        desktop_items=_read_desktop_items(),
        monitors=_read_monitors(),
        screenshot_portal_available=shot_ok,
        screencast_portal_available=cast_ok,
    )


def capture_portal_screenshot(
    callback: Callable[[bool, str], None],
    *,
    interactive: bool = False,
) -> None:
    """Request a real desktop screenshot via org.freedesktop.portal.Screenshot."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        token = f"zds_{int(time.monotonic() * 1000)}"
        options = {
            "handle_token": GLib.Variant("s", token),
            "interactive": GLib.Variant("b", bool(interactive)),
            "modal": GLib.Variant("b", True),
        }
        res = bus.call_sync(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Screenshot",
            "Screenshot",
            GLib.Variant("(sa{sv})", ("", options)),
            GLib.VariantType("(o)"),
            Gio.DBusCallFlags.NONE,
            3000,
            None,
        )
        req_path = res.unpack()[0]
    except Exception as exc:
        GLib.idle_add(lambda: (callback(False, str(exc)), False)[1])
        return

    sub_id_holder: list[int] = [0]

    def on_response(_conn, _sender, _obj_path, _iface, _signal, params) -> None:
        if sub_id_holder[0]:
            bus.signal_unsubscribe(sub_id_holder[0])
            sub_id_holder[0] = 0
        code, results = params.unpack()
        if code == 0 and results.get("uri"):
            path = _resolve_uri_to_path(str(results["uri"]))
            if path:
                callback(True, path)
                return
        callback(False, "cancelled" if code == 1 else "unavailable")

    sub_id_holder[0] = bus.signal_subscribe(
        "org.freedesktop.portal.Desktop",
        "org.freedesktop.portal.Request",
        "Response",
        req_path,
        None,
        Gio.DBusSignalFlags.NO_MATCH_RULE,
        on_response,
    )
