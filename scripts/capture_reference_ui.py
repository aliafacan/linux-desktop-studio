"""Capture mapped reference pages only after controller and GTK layout readiness."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # type: ignore

from applications import ApplicationRegistry, UnifiedApplication, SOURCE_APT, SOURCE_FLATPAK
from preferences import AppPreferences, PreferencesStore
from ui import IconSettingsWindow


parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("language", choices=("tr", "en"))
parser.add_argument("theme", choices=("light", "dark"))
parser.add_argument("width", type=int, nargs="?", default=1366)
parser.add_argument("height", type=int, nargs="?", default=768)
parser.add_argument("--pages", nargs="+", default=(
    "overview", "system_information", "desktop_settings", "icon_settings",
    "launchers", "layouts", "extensions", "applications", "startup", "services",
    "permissions", "power", "maintenance", "diagnostics", "profiles", "history",
    "help", "disk_health",
))
parser.add_argument("--timeout", type=float, default=20.0)
parser.add_argument("--layout-report", action="store_true", help="Print allocated and preferred widget geometry.")
parser.add_argument("--extension-detail", action="store_true", help="Also capture the selected extension detail view at narrow widths.")
parser.add_argument("--disk-history-fixture", action="store_true",
                    help="Render the History tab with clearly labeled deterministic fixture measurements.")
parser.add_argument("--application-fixture", action="store_true",
                    help="Use deterministic installed-app rows when host package providers are unavailable.")
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)

# Keep inventory update checks deterministic and do not mutate the real home:
# isolated_gtk.sh supplies temporary HOME/XDG directories to this process.
ApplicationRegistry.refresh_update_cache_silent = lambda self: None
store = PreferencesStore()
store.save(AppPreferences(language=args.language, theme=args.theme, scale="100"))
# Fixture captures must not race the real provider worker started by the shell
# constructor; the fixture itself is the complete, deterministic inventory.
if args.application_fixture:
    IconSettingsWindow.reload_applications_async = lambda self: None
window = IconSettingsWindow(None, store)
window.set_title("Desktop Studio")
window.resize(args.width, args.height)
window.show_all()
window.connect("destroy", lambda *_: Gtk.main_quit())

pages = list(args.pages)
if args.extension_detail and "extensions" in pages:
    pages.insert(pages.index("extensions") + 1, "extensions_detail")
index = 0
stable_layouts = 0
last_layout = None
started_at = 0.0
failed = False
fixture_prepared = False
application_fixture_prepared = False


def controller_ready(page: str) -> tuple[bool, str]:
    if page == "disk_health":
        controller = window.disk_health_page
        if controller._busy or not controller._inventoried:
            return False, "waiting for drive inventory/measurement"
        if controller.devices and (controller._selected() is None or not controller.body.get_children()):
            return False, "waiting for selected drive details"
        return True, "drive data ready" if controller.devices else "completed empty/error state"
    if page in {"extensions", "extensions_detail"}:
        controller = window.extensions_page
        if controller._busy or not controller._has_loaded:
            return False, "waiting for extension inventory"
        if not controller.installed_list.get_children():
            return False, "waiting for populated rows or explicit empty state"
        if controller.extensions and controller._selected_extension is None:
            return False, "waiting for selected extension details"
        if page == "extensions_detail" and not controller.extension_workspace.get_mapped():
            return False, "waiting for mapped extension detail"
        return True, "extension list and selected details ready" if controller.extensions else "completed unavailable/empty state"
    if page == "overview":
        controller = window.overview_page
        if controller.distribution.get_text() == "":
            return False, "waiting for overview summary"
        if not controller._gpu_loaded:
            return False, "waiting for hardware identity probe"
        if controller._cpu_source:
            return False, "waiting for CPU utilization sample"
        return True, "overview summary ready"
    if page == "applications":
        if args.application_fixture and not application_fixture_prepared:
            return True, "preparing deterministic application fixture"
        if window.applications_loading:
            return False, "waiting for application inventory"
        controller = getattr(window, "applications_page", None)
        if controller is not None and not controller.listbox.get_children() and window.applications:
            return False, "waiting for populated application rows"
        return True, "application inventory ready"
    if page == "permissions":
        controller = window.permissions_page
        if controller._busy or not controller._has_loaded:
            return False, "waiting for Flatpak inventory"
        if controller.apps and not controller.app_listbox.get_children():
            return False, "waiting for populated permission rows"
        if controller.apps and controller.selected_snapshot is None:
            return False, "waiting for selected permission details"
        return True, "permission inventory and details ready"
    # All remaining routes expose an explicit loaded/busy pair.  Do not take
    # a screenshot of their transient spinner merely because the widget is
    # mapped; unavailable and empty states are valid completed states.
    controller_names = {
        "system_information": "system_information_page",
        "desktop_settings": "desktop_settings_page",
        "power": "power_page",
        "maintenance": "maintenance_page",
        "diagnostics": "diagnostics_page",
        "services": "services_page",
        "startup": "startup_page",
    }
    name = controller_names.get(page)
    controller = getattr(window, name, None) if name else None
    if controller is not None:
        loaded = bool(getattr(controller, "_has_loaded", True))
        busy = bool(getattr(controller, "_busy", False) or getattr(controller, "_loading", False))
        if busy or not loaded:
            return False, f"waiting for {page} data"
        return True, f"{page} completed state ready"
    return True, "synchronous page mapped"


def active_and_mapped(page: str) -> tuple[bool, Gtk.Widget | None]:
    target = "extensions" if page == "extensions_detail" else page
    if window._current_page_key != target:
        return False, None
    widget = window._page_scrollers.get(target)
    return bool(widget and widget.get_mapped()), widget


def report_layout(page: str) -> None:
    page = "extensions" if page == "extensions_detail" else page
    def measure(name: str, widget: Gtk.Widget) -> None:
        minimum, natural = widget.get_preferred_width()
        hmin, hnat = widget.get_preferred_height()
        request = widget.get_size_request()
        print(f"LAYOUT {page} {name}: allocated={widget.get_allocated_width()}x{widget.get_allocated_height()} "
              f"preferred_width={minimum}/{natural} preferred_height={hmin}/{hnat} hexpand={widget.get_hexpand()} vexpand={widget.get_vexpand()} "
              f"request={request[0]}x{request[1]} halign={widget.get_halign().value_nick} valign={widget.get_valign().value_nick}")

    measure("page", window._page_builders[page])
    measure("page_scroller", window._page_scrollers[page])
    if page == "overview":
        controller = window.overview_page
        for name in ("identity", "metrics_flow", "disk_rows", "quick_flow"):
            measure(name, getattr(controller, name))
        for key, card in controller.metrics.items():
            measure(f"metric_{key}", card)
    elif page == "disk_health":
        controller = window.disk_health_page
        for name in ("drive_choices", "selector", "body_scroll", "body"):
            measure(name, getattr(controller, name))
        for index, child in enumerate(controller.drive_choices.get_children()):
            measure(f"drive_choice_{index}", child)
    elif page == "extensions":
        controller = window.extensions_page
        for name in ("header", "banner_slot", "notebook", "installed_tab", "installed_toolbar",
                     "installed_workspace", "installed_scroll", "extension_detail_scroll"):
            measure(name, getattr(controller, name))
        for index, row in enumerate(controller.installed_list.get_children()[:2]):
            measure(f"row_{index}", row)
        if isinstance(controller.installed_workspace, Gtk.Paned):
            print(f"LAYOUT {page} paned_position={controller.installed_workspace.get_position()}")
    elif page == "applications":
        controller = window.applications_page
        for name, widget in (("header", controller.header), ("header_text", controller.header.text_box),
                             ("header_title", controller.header.title_label), ("header_subtitle", controller.header.subtitle_label),
                             ("header_actions", controller.header.action_box), ("search", controller.search_entry),
                             ("responsive", controller.responsive), ("mobile_stack", controller.mobile_stack),
                             ("mobile_list", controller.mobile_list_page), ("mobile_detail", controller.mobile_detail_page),
                             ("detail", controller.detail_card), ("stack", controller.stack),
                             ("listbox", controller.listbox)):
            measure(name, widget)


def finish_page(state: str) -> bool:
    global index, stable_layouts, last_layout, started_at, fixture_prepared, application_fixture_prepared
    mapped, widget = active_and_mapped(pages[index])
    ready, reason = controller_ready(pages[index])
    if time.monotonic() - started_at > args.timeout:
        print(f"CAPTURE TIMEOUT {pages[index]}: active={mapped}, ready={reason}", file=sys.stderr)
        abort_capture()
        return GLib.SOURCE_REMOVE
    if not mapped or not ready or widget is None or widget.get_allocated_width() <= 0 or widget.get_allocated_height() <= 0:
        stable_layouts = 0
        GLib.timeout_add(80, finish_page, state)
        return GLib.SOURCE_REMOVE

    if pages[index] == "disk_health" and args.disk_history_fixture and not fixture_prepared:
        controller = window.disk_health_page
        drive = controller._selected()
        if drive is not None:
            now = datetime.now(timezone.utc)
            controller.records[drive.identity] = [
                {"measured_at": (now - timedelta(hours=hours)).isoformat(),
                 "temperature_c": value}
                for hours, value in ((50, 36.0), (38, 38.0), (26, 37.0), (14, 41.0), (2, 40.0))
            ]
            controller._history_metric = "temperature_c"
            controller._history_days = "7"
            controller._tab_key = "history"
            controller._render_details()
            fixture_prepared = True
            stable_layouts = 0
            last_layout = None
            GLib.timeout_add(80, finish_page, state)
            return GLib.SOURCE_REMOVE

    if pages[index] == "applications" and args.application_fixture and not application_fixture_prepared:
        window.applications = [
            UnifiedApplication(id="org.gnome.Calculator", name="Calculator", source=SOURCE_FLATPAK,
                               version="46.1", package_name="org.gnome.Calculator",
                               desktop_file="/usr/share/applications/org.gnome.Calculator.desktop",
                               executable="/usr/bin/gnome-calculator", install_path="/var/lib/flatpak/app/org.gnome.Calculator"),
            UnifiedApplication(id="org.gnome.TextEditor", name="Text Editor", source=SOURCE_APT,
                               version="46.2", package_name="gnome-text-editor",
                               desktop_file="/usr/share/applications/org.gnome.TextEditor.desktop",
                               executable="/usr/bin/gnome-text-editor", install_path="/usr"),
        ]
        window.applications_loading = False
        window.applications_busy = False
        window.applications_status.set_text("")
        window.applications_status.hide()
        window.applications_page.render()
        application_fixture_prepared = True
        stable_layouts = 0
        last_layout = None
        GLib.timeout_add(80, finish_page, state)
        return GLib.SOURCE_REMOVE

    layout = (window.get_allocated_width(), window.get_allocated_height(),
              widget.get_allocated_width(), widget.get_allocated_height())
    if layout == last_layout:
        stable_layouts += 1
    else:
        last_layout = layout
        stable_layouts = 0
    if stable_layouts < 2:
        GLib.timeout_add(80, finish_page, state)
        return GLib.SOURCE_REMOVE

    native = window.get_window()
    if native is None:
        print(f"CAPTURE FAILED {pages[index]}: no mapped GDK window", file=sys.stderr)
        abort_capture()
        return GLib.SOURCE_REMOVE
    widget.queue_draw()
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    native.process_updates(True)
    Gdk.Display.get_default().sync()
    root = Gdk.get_default_root_window()
    origin = native.get_origin()
    root_width, root_height = root.get_width(), root.get_height()
    window_width, window_height = native.get_width(), native.get_height()
    print(f"DISPLAY root={root_width}x{root_height} window={window_width}x{window_height} origin={origin[-2]}x{origin[-1]}")
    if origin[-2] < 0 or origin[-1] < 0 or origin[-2] + window_width > root_width or origin[-1] + window_height > root_height:
        print(f"CAPTURE FAILED {pages[index]}: window exceeds Xvfb root; use scripts/isolated_gtk.sh", file=sys.stderr)
        abort_capture()
        return GLib.SOURCE_REMOVE
    x, y = origin[-2], origin[-1]
    pixbuf = Gdk.pixbuf_get_from_window(root, x, y, window_width, window_height)
    if pixbuf is None:
        print(f"CAPTURE FAILED {pages[index]}: screenshot read returned no pixels", file=sys.stderr)
        abort_capture()
        return GLib.SOURCE_REMOVE
    filename = "disk_health_history_fixture.png" if pages[index] == "disk_health" and args.disk_history_fixture else f"{pages[index]}.png"
    path = args.output / filename
    pixbuf.savev(str(path), "png", [], [])
    metadata = {
        "image": str(path),
        "route": pages[index],
        "language": args.language,
        "theme": args.theme,
        "target_window": {"width": args.width, "height": args.height},
        "actual_window": {"width": window_width, "height": window_height},
        "root": {"width": root_width, "height": root_height},
        "origin": {"x": origin[-2], "y": origin[-1]},
        "content_allocation": {"width": widget.get_allocated_width(), "height": widget.get_allocated_height()},
        "readiness": reason,
        "loading": False,
        "fixture": (pages[index] == "applications" and args.application_fixture)
                   or (pages[index] == "disk_health" and args.disk_history_fixture),
        "data_source": (
            "deterministic application fixture" if pages[index] == "applications" and args.application_fixture else
            "deterministic disk history fixture" if pages[index] == "disk_health" and args.disk_history_fixture else
            "isolated session / host data"
        ),
    }
    path.with_suffix(".json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.layout_report:
        report_layout(pages[index])
    fixture_note = "; deterministic fixture data" if filename.endswith("fixture.png") else ""
    print(f"CAPTURED {path} ({pixbuf.get_width()}x{pixbuf.get_height()}; {reason}{fixture_note}; layout stable)")
    if filename.endswith("fixture.png"):
        path.with_suffix(".label.txt").write_text(
            "DETERMINISTIC FIXTURE — sample points used only to verify chart rendering; not live disk measurements.\n",
            encoding="utf-8",
        )
    index += 1
    if index >= len(pages):
        close_window()
        return GLib.SOURCE_REMOVE
    GLib.idle_add(advance)
    return GLib.SOURCE_REMOVE


def abort_capture() -> None:
    global failed
    failed = True
    close_window()


def close_window() -> None:
    if hasattr(window, "disk_health_page"):
        window.disk_health_page.cleanup()
    if hasattr(window, "extensions_page"):
        window.extensions_page.cleanup()
    if hasattr(window, "desktop_watcher"):
        window.desktop_watcher.stop()
    window.destroy()


def advance() -> bool:
    global stable_layouts, last_layout, started_at
    if index >= len(pages):
        close_window()
        return GLib.SOURCE_REMOVE
    page = pages[index]
    if page == "extensions_detail":
        window.extensions_page._detail_open = True
        window.extensions_page._sync_detail_layout()
    else:
        window._navigate_to(page)
    stable_layouts = 0
    last_layout = None
    started_at = time.monotonic()
    ready, reason = controller_ready(page)
    print(f"WAITING {page}: {reason if not ready else 'awaiting active mapped page and stable draw'}")
    GLib.timeout_add(80, finish_page, "")
    return GLib.SOURCE_REMOVE


GLib.idle_add(advance)
Gtk.main()
if failed:
    raise SystemExit(1)
