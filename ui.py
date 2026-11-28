#!/usr/bin/env python3
"""GTK arayuzu."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import os
import re
import threading
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango  # pyright: ignore[reportMissingModuleSource]

from zorin_ui.gtk3 import (
    empty_state,
    info_row,
    inline_banner,
    page_header,
    resolve_symbolic_icon,
)
from studio.core.app_inventory import (
    detect_distro_info,
    export_inventory_json,
    find_sourcedock_binary,
    open_in_sourcedock_details,
    open_sourcedock_updates,
)
from studio.core.history import ActionHistoryStore
from studio.ui.components import metric_card, responsive_flowbox
from studio.ui.navigation import FOOTER_ITEMS, NAV_GROUPS, PAGE_ORDER
from studio.ui.pages.diagnostics_page import DiagnosticsPageController
from studio.ui.pages.history_page import HistoryPageController
from studio.ui.pages.profiles_page import ProfilesPageController
from studio.ui.pages.services_page import ServicesPageController
from studio.ui.pages.startup_page import StartupPageController
from studio.ui.theme_bridge import apply_studio_theme, build_studio_css
from backend import AuthRequiredError, BackendError, IconSettingsBackend, SessionState
from autostart import AutostartManager, WatcherAutostartManager
from applications import (
    SOURCE_APPIMAGE,
    SOURCE_APT,
    SOURCE_FLATPAK,
    SOURCE_SNAP,
    ApplicationIssue,
    ApplicationRegistry,
    ApplicationSnapshot,
    UnifiedApplication,
)
from desktop_watcher import DesktopWatcher
from constants import APP_ICON_NAME, APP_VERSION, CUSTOM_SETTING, PREVIEW_DEBOUNCE_MS, IconValues
from desktop_layouts import DesktopLayoutService, LayoutError
from desktop_entries import DesktopEntryInfo, DesktopEntryStore
from i18n import t, translate_backend_message
from layout_store import LayoutRecord, LayoutStore
from preferences import PreferencesStore
from theme import get_theme_css


_AC_ICON = 0
_AC_NAME = 1
_AC_SOURCE = 2
_AC_VERSION = 3
_AC_SIZE_KIB = 4
_AC_SIZE_STR = 5
_AC_LAST_UPDATED = 6
_AC_LOCATION = 7
_AC_APP = 8


class OperationProgressWindow(Gtk.Window):
    """Small, minimizable progress window with one-line operation status."""

    def __init__(self, title: str, message: str, parent: Gtk.Window) -> None:
        super().__init__(title=title)
        self.set_default_size(420, 140)
        self.set_resizable(True)
        self.set_deletable(True)
        self.set_skip_taskbar_hint(False)
        self.set_skip_pager_hint(False)
        self.set_decorated(True)
        self.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.get_style_context().add_class("icon-settings-window")
        self._done = False
        self._download_total_kib: int | None = None
        self._download_seen_kib = 0
        self._download_seen_items = 0
        self._install_total_items: int | None = None
        self.connect("delete-event", self._on_delete_event)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.set_spacing(10)
        content.set_margin_top(16)
        content.set_margin_bottom(8)
        content.set_margin_start(16)
        content.set_margin_end(16)
        self.add(content)

        if message:
            msg_label = Gtk.Label()
            msg_label.set_markup(f"<b>{GLib.markup_escape_text(message)}</b>")
            msg_label.set_xalign(0)
            content.pack_start(msg_label, False, False, 0)

        self._progress = Gtk.ProgressBar()
        self._progress.set_pulse_step(0.05)
        content.pack_start(self._progress, False, False, 0)

        self._title_label = Gtk.Label(label="Hazırlanıyor...")
        self._title_label.set_xalign(0)
        self._title_label.set_ellipsize(Pango.EllipsizeMode.END)
        content.pack_start(self._title_label, False, False, 0)

        self._status_label = Gtk.Label()
        self._status_label.set_xalign(0)
        self._status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_label.get_style_context().add_class("dim-label")
        content.pack_start(self._status_label, False, False, 0)

        self._details_expander = Gtk.Expander(label="Detaylar")
        details_scroller = Gtk.ScrolledWindow()
        details_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        details_scroller.set_min_content_height(180)
        self._log_view = Gtk.TextView()
        self._log_view.set_editable(False)
        self._log_view.set_cursor_visible(False)
        self._log_view.set_monospace(True)
        self._log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._log_view.set_margin_start(8)
        self._log_view.set_margin_end(8)
        self._log_view.set_margin_top(6)
        self._log_view.set_margin_bottom(6)
        self._log_buf = self._log_view.get_buffer()
        details_scroller.add(self._log_view)
        self._details_expander.add(details_scroller)
        content.pack_start(self._details_expander, True, True, 0)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        button_row.set_halign(Gtk.Align.END)
        content.pack_start(button_row, False, False, 0)

        self._minimize_btn = Gtk.Button(label="Küçült")
        self._minimize_btn.connect("clicked", lambda _button: self.iconify())
        button_row.pack_start(self._minimize_btn, False, False, 0)

        self._close_btn = Gtk.Button(label="Kapat")
        self._close_btn.get_style_context().add_class("suggested-action")
        self._close_btn.set_sensitive(False)
        self._close_btn.connect("clicked", lambda _button: self.destroy())
        button_row.pack_start(self._close_btn, False, False, 0)

        self._pulse_id: int | None = GLib.timeout_add(60, self._pulse)
        self.show_all()

    def _pulse(self) -> bool:
        self._progress.pulse()
        return True

    def append_log(self, text: str) -> None:
        if not text.strip():
            return
        self._append_detail(text)
        parsed = self._consume_package_progress(text)
        if parsed:
            return

        percent_match = re.search(r"(\d{1,3})\s*%", text)
        if percent_match:
            if self._pulse_id is not None:
                GLib.source_remove(self._pulse_id)
                self._pulse_id = None
            percent = max(0, min(100, int(percent_match.group(1))))
            self._progress.set_fraction(percent / 100)
            self._progress.set_text(f"%{percent}")
            self._progress.set_show_text(True)
        elif "tamamlandı" in text.lower() or "complete" in text.lower():
            self._progress.set_fraction(1.0)
            self._progress.set_text("%100")
            self._progress.set_show_text(True)

        status_text = self._summarize_progress_line(text)
        if status_text:
            self._status_label.set_text(status_text[:180])

    def _append_detail(self, text: str) -> None:
        if not text.strip():
            return
        buf = self._log_buf
        if buf.get_char_count() > 0:
            buf.insert(buf.get_end_iter(), "\n")
        buf.insert(buf.get_end_iter(), text.rstrip())
        mark = buf.create_mark(None, buf.get_end_iter(), False)
        self._log_view.scroll_mark_onscreen(mark)
        buf.delete_mark(mark)

    def _consume_package_progress(self, text: str) -> bool:
        clean_text = re.sub(r"\s+", " ", text).strip()
        lowered = clean_text.lower()
        if "lock-frontend" in lowered or "kilidi alınamadı" in lowered or "önbellek kilidi bekleniyor" in lowered:
            self._title_label.set_text("APT başka bir işlem tarafından kullanılıyor")
            self._status_label.set_text("Diğer kurulum veya güncelleme bitince tekrar dene.")
            return True

        total_match = re.search(
            r"(?:(?P<cached_num>[0-9][0-9.,]*)\s*(?P<cached_unit>[kmgt]?b)/)?(?P<total_num>[0-9][0-9.,]*)\s*(?P<total_unit>[kmgt]?b)\s+arşiv",
            clean_text,
            re.IGNORECASE,
        )
        if total_match:
            self._download_total_kib = self._human_size_to_kib(total_match.group("total_num"), total_match.group("total_unit"))
            if total_match.group("cached_num") and total_match.group("cached_unit"):
                self._download_seen_kib = self._human_size_to_kib(
                    total_match.group("cached_num"),
                    total_match.group("cached_unit"),
                )
            self._title_label.set_text("İndirme hazırlanıyor")
            if self._download_total_kib:
                self._update_download_status()
            return True

        count_match = re.search(
            r"(\d+)\s+paket yükseltilecek,\s+(\d+)\s+yeni paket kurulacak",
            clean_text,
            re.IGNORECASE,
        )
        if count_match:
            self._install_total_items = int(count_match.group(1)) + int(count_match.group(2))
            self._title_label.set_text(f"{self._install_total_items} paket işlenecek")
            return True

        download_match = re.search(r"^(?:İndir|Get):\s*(\d+)\s+(.+?)\[([0-9][0-9.,]*)\s*([kmgt]?b)\]", clean_text, re.IGNORECASE)
        if download_match:
            index = int(download_match.group(1))
            package_name = self._package_name_from_apt_download(download_match.group(2))
            size_kib = self._human_size_to_kib(download_match.group(3), download_match.group(4))
            if index > self._download_seen_items:
                self._download_seen_items = index
                self._download_seen_kib += size_kib

            self._title_label.set_text(f"İndiriliyor: {package_name}")
            if self._download_total_kib:
                self._update_download_status()
            else:
                self._status_label.set_text(f"Paket boyutu: {self._format_kib(size_kib)}")
            return True

        if lowered.startswith(("paket listeleri", "bağımlılık", "durum bilgisi", "yükseltme hesaplanıyor")):
            self._title_label.set_text(self._summarize_progress_line(clean_text))
            return True

        database_match = re.search(r"veritabanı okunuyor.*?(\d{1,3})%", lowered)
        if database_match:
            percent = max(0, min(100, int(database_match.group(1))))
            self._title_label.set_text("Paket veritabanı okunuyor")
            self._status_label.set_text(f"%{percent} tamamlandı")
            self._progress.set_fraction(percent / 100)
            self._progress.set_text(f"%{percent}")
            self._progress.set_show_text(True)
            return True

        unpack_match = re.search(r"paket açılıyor:\s*([^\s(]+)", clean_text, re.IGNORECASE)
        if unpack_match:
            self._title_label.set_text(f"Kuruluyor: {unpack_match.group(1)}")
            self._status_label.set_text("Paket açılıyor...")
            return True

        configure_match = re.search(r"ayarlanıyor:\s*([^\s(]+)", clean_text, re.IGNORECASE)
        if configure_match:
            self._title_label.set_text(f"Ayarlanıyor: {configure_match.group(1)}")
            self._status_label.set_text("Kurulum tamamlanıyor...")
            return True

        trigger_match = re.search(r"tetikleyiciler işleniyor:\s*([^\s(]+)", clean_text, re.IGNORECASE)
        if trigger_match:
            self._title_label.set_text(f"Tetikleyiciler işleniyor: {trigger_match.group(1)}")
            self._status_label.set_text("Sistem kayıtları güncelleniyor...")
            return True

        return False

    def _update_download_status(self) -> None:
        if not self._download_total_kib:
            return
        fraction = max(0.0, min(1.0, self._download_seen_kib / self._download_total_kib))
        self._progress.set_fraction(fraction)
        self._progress.set_text(f"%{int(fraction * 100)}")
        self._progress.set_show_text(True)
        self._status_label.set_text(
            f"{self._format_kib(self._download_seen_kib)} / {self._format_kib(self._download_total_kib)}"
        )

    def _package_name_from_apt_download(self, body: str) -> str:
        tokens = body.split()
        arch_tokens = {"all", "amd64", "arm64", "i386", "armhf"}
        for index in range(len(tokens) - 2, 1, -1):
            if tokens[index] in arch_tokens and tokens[index - 1] not in arch_tokens:
                return tokens[index - 1]
        for token in reversed(tokens):
            if "/" not in token and token not in arch_tokens and not re.match(r"^\d", token):
                return token
        return "paket"

    def _human_size_to_kib(self, number: str, unit: str) -> int:
        normalized_number = number
        if "," in normalized_number:
            normalized_number = normalized_number.replace(".", "").replace(",", ".")
        elif re.match(r"^\d{1,3}(\.\d{3})+$", normalized_number):
            normalized_number = normalized_number.replace(".", "")
        value = float(normalized_number)
        normalized = unit.lower()
        multipliers = {
            "b": 1 / 1024,
            "kb": 1,
            "mb": 1024,
            "gb": 1024 * 1024,
            "tb": 1024 * 1024 * 1024,
        }
        return max(1, int(value * multipliers.get(normalized, 1)))

    def _format_kib(self, kib: int) -> str:
        if kib >= 1024 * 1024:
            return f"{kib / (1024 * 1024):.1f} GB"
        if kib >= 1024:
            return f"{kib / 1024:.1f} MB"
        return f"{kib} KB"

    def _summarize_progress_line(self, text: str) -> str:
        clean_text = re.sub(r"\s+", " ", text).strip()
        lowered = clean_text.lower()
        if not clean_text or lowered.startswith("warning: apt does not have"):
            return ""
        if "paket listeleri okunuyor" in lowered or "reading package lists" in lowered:
            return "Paket listeleri okunuyor..."
        if "bağımlılık ağacı" in lowered:
            return "Bağımlılıklar hesaplanıyor..."
        if "durum bilgisi" in lowered:
            return "Paket durumları okunuyor..."
        if "yükseltme hesaplanıyor" in lowered:
            return "Yükseltme hesaplanıyor..."
        if "güncellemeler aranıyor" in lowered or "looking for updates" in lowered:
            return "Güncellemeler aranıyor..."
        if "güncelleniyor" in lowered or "updating" in lowered:
            return clean_text
        if "yapacak bir şey yok" in lowered or "nothing to do" in lowered:
            return "Yapacak bir şey yok."
        if clean_text.startswith(("E:", "hata:", "error:")):
            return "İşlem tamamlanamadı."
        return clean_text

    def finish(self, success: bool, message: str) -> None:
        self._done = True
        if self._pulse_id is not None:
            GLib.source_remove(self._pulse_id)
            self._pulse_id = None
        self._progress.set_fraction(1.0 if success else 0.0)
        self._progress.set_text("%100" if success else "")
        self._progress.set_show_text(success)
        color = "#59d38c" if success else "#ff7f7f"
        self._status_label.set_markup(
            f'<span foreground="{color}" weight="bold">{GLib.markup_escape_text(message)}</span>'
        )
        self._title_label.set_text("Tamamlandı" if success else "İşlem tamamlanamadı")
        self._close_btn.set_sensitive(True)
        self._close_btn.grab_focus()

    def _on_delete_event(self, _window: Gtk.Window, _event) -> bool:
        if not self._done:
            self.iconify()
            return True
        return False


class IconSettingsWindow(Gtk.Window):
    def __init__(
        self,
        backend: IconSettingsBackend | None,
        preferences_store: PreferencesStore,
        backend_error: str = "",
        initial_page: str = "overview",
    ):
        self.preferences_store = preferences_store
        self.preferences = self.preferences_store.load()
        super().__init__(title=t(self.preferences.language, "app_title"))
        self.backend = backend
        self.backend_error = backend_error
        self.desktop_store = DesktopEntryStore()
        self.layout_service = DesktopLayoutService()
        self.layout_store = LayoutStore()
        self.history_store = ActionHistoryStore()
        self.application_registry = ApplicationRegistry()
        self.autostart = AutostartManager()
        self.watcher_autostart = WatcherAutostartManager()
        self.desktop_watcher = DesktopWatcher(preferences_store)
        self.desktop_watcher.start()
        self.revert_state = self.backend.load_state() if self.backend is not None else None
        self.last_preview_state = self.revert_state
        self.preview_source_id = None
        self.has_unsaved_preview = False
        self.is_updating_sliders = False
        self.is_refreshing_selectors = False
        self.css_provider = Gtk.CssProvider()
        self.selected_desktop_path: str | None = None
        self.selected_layout_key: str | None = None
        self.desktop_item_count = 0
        self.applications: list[UnifiedApplication] = []
        self.application_issues: list[ApplicationIssue] = []
        self.application_provider_errors: list[str] = []
        self.application_filter_source = "all"
        self.application_search_text = ""
        self.applications_loading = False
        self.applications_busy = False
        self.application_filter_buttons: dict[str, Gtk.ToggleButton] = {}
        self.filtered_applications: list[UnifiedApplication] = []
        self._compact_sidebar: bool | None = None
        self._sidebar_collapsed_override: bool | None = None
        self._nav_buttons: dict[str, Gtk.ToggleButton] = {}
        self._nav_labels: dict[str, Gtk.Label] = {}
        self._nav_group_labels: dict[str, Gtk.Label] = {}
        self._current_page_key = initial_page if initial_page in PAGE_ORDER else "overview"

        self.set_default_size(1040, 680)
        self.set_size_request(640, 480)
        self.set_icon_name(APP_ICON_NAME)
        self.set_border_width(0)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_resizable(True)
        self.connect("delete-event", self.on_delete_event)
        self.get_style_context().add_class("kit-window")
        self.get_style_context().add_class("icon-settings-window")

        self._build_ui()
        if self.revert_state is not None:
            self._set_slider_values(self.revert_state.effective_values)
            self._update_value_labels()
        self._apply_theme()
        self._refresh_texts()
        self._set_status(t(self.preferences.language, "status_ready"), "#666666")
        self.reload_applications_async()

    def _ask_sudo_password(
        self,
        retry: bool,
        message_key: str = "password_message",
        retry_key: str = "password_retry",
    ) -> str | None:
        dialog = Gtk.Dialog(
            title=t(self.preferences.language, "password_title"),
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "password_continue"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)

        content = dialog.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        message = t(self.preferences.language, message_key if not retry else retry_key)
        label = Gtk.Label(label=message)
        label.set_line_wrap(True)
        label.set_xalign(0)
        content.pack_start(label, False, False, 0)

        entry = Gtk.Entry()
        entry.set_visibility(False)
        entry.set_activates_default(True)
        entry.set_placeholder_text(t(self.preferences.language, "password_placeholder"))
        content.pack_start(entry, False, False, 0)

        dialog.show_all()
        response = dialog.run()
        password = entry.get_text()
        dialog.destroy()

        if response != Gtk.ResponseType.OK:
            return None
        return password

    def _run_with_auth_retry(self, action: Callable[[], None]) -> bool:
        retry = False
        while True:
            try:
                action()
                return True
            except AuthRequiredError as exc:
                password = self._ask_sudo_password(retry=retry or exc.password_failed)
                if password is None:
                    self._set_status(t(self.preferences.language, "status_cancelled"), "#cc7a00")
                    return False
                self.backend.set_sudo_password(password)
                retry = True
            except BackendError as exc:
                self._set_status(translate_backend_message(self.preferences.language, str(exc)), "red")
                return False

    def _build_ui(self) -> None:
        self.header = Gtk.HeaderBar()
        self.header.get_style_context().add_class("kit-headerbar")
        self.header.set_show_close_button(True)
        self.header.set_decoration_layout(":minimize,maximize,close")
        self.header.set_title("Desktop Studio")
        self.set_titlebar(self.header)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.add(root)

        self.sidebar_scroller = Gtk.ScrolledWindow()
        self.sidebar_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sidebar_scroller.set_size_request(260, -1)
        root.pack_start(self.sidebar_scroller, False, False, 0)

        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.sidebar.get_style_context().add_class("kit-sidebar")
        self.sidebar_scroller.add(self.sidebar)

        self.sidebar_toggle = Gtk.Button()
        self.sidebar_toggle.get_style_context().add_class("kit-logo-button")
        brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        brand_icon = Gtk.Image.new_from_icon_name(APP_ICON_NAME, Gtk.IconSize.DND)
        brand_icon.set_pixel_size(24)
        brand_box.pack_start(brand_icon, False, False, 0)
        self.brand_label = Gtk.Label(label="Desktop Studio", xalign=0)
        brand_box.pack_start(self.brand_label, True, True, 0)
        self.sidebar_toggle.add(brand_box)
        self.sidebar_toggle.connect("clicked", self._on_sidebar_toggle)
        self.sidebar.pack_start(self.sidebar_toggle, False, False, 0)

        for group_key, items in NAV_GROUPS:
            group_lbl = Gtk.Label(xalign=0)
            group_lbl.get_style_context().add_class("kit-caption")
            group_lbl.get_style_context().add_class("kit-sidebar-group")
            self.sidebar.pack_start(group_lbl, False, False, 0)
            self._nav_group_labels[group_key] = group_lbl
            for item in items:
                btn, lbl = self._make_nav_button(item.icon_name, is_toggle=True)
                btn.connect("clicked", self._on_nav_clicked, item.key)
                self.sidebar.pack_start(btn, False, False, 0)
                self._nav_buttons[item.key] = btn
                self._nav_labels[item.key] = lbl

        self.sidebar.pack_start(Gtk.Box(), True, True, 0)

        for item in FOOTER_ITEMS:
            if item.key == "settings":
                btn, lbl = self._make_nav_button(item.icon_name, is_toggle=False)
                btn.connect("clicked", self.on_open_settings)
                self.footer_settings_btn = btn
            else:
                btn, lbl = self._make_nav_button(item.icon_name, is_toggle=True)
                btn.connect("clicked", self._on_nav_clicked, item.key)
                self._nav_buttons[item.key] = btn
            self.sidebar.pack_start(btn, False, False, 0)
            self._nav_labels[item.key] = lbl

        self.pages = Gtk.Notebook()
        self.pages.set_show_tabs(False)
        self.pages.set_show_border(False)
        self.pages.get_style_context().add_class("kit-content")
        root.pack_start(self.pages, True, True, 0)

        self._page_builders: dict[str, Gtk.Box] = {}
        for page_key in PAGE_ORDER:
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            page_box.set_margin_top(12)
            page_box.set_margin_bottom(18)
            page_box.set_margin_start(16)
            page_box.set_margin_end(16)
            scroller.add(page_box)
            self.pages.append_page(scroller, Gtk.Label(label=page_key))
            self._page_builders[page_key] = page_box

        self._build_overview_page(self._page_builders["overview"])
        self._build_settings_page(self._page_builders["icon_settings"])
        self._build_desktop_entries_page(self._page_builders["launchers"])
        self._build_layouts_page(self._page_builders["layouts"])
        self._build_applications_page(self._page_builders["applications"])
        self.startup_page = StartupPageController(self, self._page_builders["startup"], self.history_store)
        self.services_page = ServicesPageController(self, self._page_builders["services"], self.history_store)
        self.diagnostics_page = DiagnosticsPageController(self, self._page_builders["diagnostics"])
        self.profiles_page = ProfilesPageController(self, self._page_builders["profiles"], self.history_store)
        self.history_page = HistoryPageController(self, self._page_builders["history"], self.history_store)
        self._build_help_page(self._page_builders["help"])

        self.connect("size-allocate", self._on_shell_size_allocate)
        self._navigate_to(self._current_page_key)

    def _make_nav_button(self, icon_name: str, *, is_toggle: bool) -> tuple[Gtk.Button, Gtk.Label]:
        btn = Gtk.ToggleButton() if is_toggle else Gtk.Button()
        btn.get_style_context().add_class("kit-nav-btn")
        btn.set_relief(Gtk.ReliefStyle.NONE)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.MENU)
        row.pack_start(icon, False, False, 0)
        lbl = Gtk.Label(xalign=0)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        row.pack_start(lbl, True, True, 0)
        btn.add(row)
        return btn, lbl

    def _navigate_to(self, page_key: str) -> None:
        if page_key not in PAGE_ORDER:
            return
        self._current_page_key = page_key
        self.pages.set_current_page(PAGE_ORDER.index(page_key))
        for key, btn in self._nav_buttons.items():
            btn.handler_block_by_func(self._on_nav_clicked)
            btn.set_active(key == page_key)
            btn.handler_unblock_by_func(self._on_nav_clicked)
        if page_key == "services" and hasattr(self, "services_page") and not self.services_page.user_units:
            self.services_page.reload_async()
        elif page_key == "diagnostics" and hasattr(self, "diagnostics_page"):
            self.diagnostics_page.reload_async()
        elif page_key == "profiles" and hasattr(self, "profiles_page"):
            self.profiles_page.reload()
        elif page_key == "history" and hasattr(self, "history_page"):
            self.history_page.reload()
        elif page_key == "overview":
            self.refresh_overview_metrics()

    def _on_nav_clicked(self, button: Gtk.ToggleButton, page_key: str) -> None:
        if not button.get_active() and self._current_page_key == page_key:
            button.handler_block_by_func(self._on_nav_clicked)
            button.set_active(True)
            button.handler_unblock_by_func(self._on_nav_clicked)
            return
        self._navigate_to(page_key)

    def _on_sidebar_toggle(self, _button: Gtk.Button) -> None:
        if self.get_size()[0] < 1000:
            return
        self._sidebar_collapsed_override = not bool(self._compact_sidebar)
        self._set_sidebar_compact(self._sidebar_collapsed_override)

    def _set_sidebar_compact(self, compact: bool) -> None:
        if compact == self._compact_sidebar:
            return
        self._compact_sidebar = compact
        if hasattr(self, "sidebar_scroller"):
            self.sidebar_scroller.set_size_request(56 if compact else 260, -1)
        self.brand_label.set_visible(not compact)
        for lbl in self._nav_labels.values():
            lbl.set_visible(not compact)
        for grp in self._nav_group_labels.values():
            grp.set_visible(not compact)

    def _on_shell_size_allocate(self, _widget: Gtk.Widget, allocation: Gdk.Rectangle) -> None:
        if allocation.width < 1000:
            self._set_sidebar_compact(True)
        elif self._sidebar_collapsed_override is not None:
            self._set_sidebar_compact(self._sidebar_collapsed_override)
        else:
            self._set_sidebar_compact(False)

    def _on_header_search_changed(self, entry: Gtk.SearchEntry) -> None:
        query = entry.get_text().strip()
        if hasattr(self, "applications_search_entry"):
            self.applications_search_entry.set_text(query)
        if query and self._current_page_key == "overview":
            self._navigate_to("applications")

    def _build_overview_page(self, container: Gtk.Box) -> None:
        self.overview_header = page_header()
        container.pack_start(self.overview_header, False, False, 0)

        self.overview_warning_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        container.pack_start(self.overview_warning_box, False, False, 0)

        self.overview_sys_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.overview_sys_card.get_style_context().add_class("kit-card")
        self.overview_sys_label = Gtk.Label(xalign=0)
        self.overview_sys_label.set_line_wrap(True)
        self.overview_sys_card.pack_start(self.overview_sys_label, False, False, 0)
        container.pack_start(self.overview_sys_card, False, False, 0)

        self.overview_metrics_flow = responsive_flowbox(spacing=12, max_per_line=4)
        self.overview_metrics_flow.set_homogeneous(True)
        container.pack_start(self.overview_metrics_flow, False, False, 0)

        self.overview_quick_box = responsive_flowbox(spacing=8, max_per_line=5)
        container.pack_start(self.overview_quick_box, False, False, 0)

        self.overview_recent_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        container.pack_start(self.overview_recent_box, False, False, 0)

    def refresh_overview_metrics(self) -> None:
        lang = self.preferences.language
        tr = lang == "tr"
        distro_id, _ = detect_distro_info()
        de = os.environ.get("XDG_CURRENT_DESKTOP", "GNOME")
        sess = os.environ.get("XDG_SESSION_TYPE", "x11").upper()
        if hasattr(self, "overview_sys_label"):
            self.overview_sys_label.set_text(
                f"{'Sistem' if tr else 'System'}: {distro_id.title()}  •  "
                f"{'Masaüstü' if tr else 'Desktop'}: {de}  •  "
                f"{'Oturum' if tr else 'Session'}: {sess}"
            )

        if hasattr(self, "overview_metrics_flow"):
            for child in self.overview_metrics_flow.get_children():
                self.overview_metrics_flow.remove(child)

            apps_val = str(len(self.applications)) if not self.applications_loading else "…"
            startup_entries = getattr(self.startup_page, "entries", [])
            enabled_startup = str(sum(1 for e in startup_entries if e.enabled))
            units = getattr(self.services_page, "user_units", [])
            svc_val = f"{sum(1 for u in units if u.active_state == 'active')} / {sum(1 for u in units if u.active_state == 'failed')}" if units else ("Bilinmiyor" if tr else "Unknown")
            layouts_val = str(len(self.layout_store.load_all()))
            profiles_val = str(len(self.profiles_page.profiles)) if hasattr(self, "profiles_page") else "0"
            diag_val = str(len(getattr(self.diagnostics_page, "diagnostics", [])))
            sd_val = ("Kurulu" if tr else "Installed") if find_sourcedock_binary() else ("Kurulu değil" if tr else "Absent")

            cards = (
                ("Uygulamalar" if tr else "Applications", apps_val, "view-app-grid-symbolic", "applications"),
                ("Etkin Başlangıç" if tr else "Active Startup", enabled_startup, "system-run-symbolic", "startup"),
                ("Servis (Aktif/Hata)" if tr else "Services (Run/Fail)", svc_val, "preferences-system-symbolic", "services"),
                ("Kayıtlı Düzenler" if tr else "Saved Layouts", layouts_val, "view-paged-symbolic", "layouts"),
                ("Profiller" if tr else "Profiles", profiles_val, "document-properties-symbolic", "profiles"),
                ("Tanılama" if tr else "Diagnostics", diag_val, "dialog-information-symbolic", "diagnostics"),
                ("SourceDock", sd_val, "folder-remote-symbolic", "applications"),
            )
            for title, val, icon_n, target in cards:
                self.overview_metrics_flow.add(
                    metric_card(title, val, icon_name=icon_n, on_click=lambda t_key=target: self._navigate_to(t_key))
                )
            self.overview_metrics_flow.show_all()

        if hasattr(self, "overview_quick_box"):
            for child in self.overview_quick_box.get_children():
                self.overview_quick_box.remove(child)
            for lbl_tr, lbl_en, target in (
                ("Yeni Profil", "New Profile", "profiles"),
                ("Başlangıç Girdileri", "Startup Apps", "startup"),
                ("Tanılamayı Aç", "Open Diagnostics", "diagnostics"),
            ):
                b = Gtk.Button(label=lbl_tr if tr else lbl_en)
                b.connect("clicked", lambda _b, t_key=target: self._navigate_to(t_key))
                self.overview_quick_box.add(b)
            self.overview_quick_box.show_all()

    def _build_placeholder_page(self, page_key: str, icon_name: str) -> None:
        container = self._page_builders[page_key]
        header = page_header()
        container.pack_start(header, False, False, 0)
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        container.pack_start(holder, True, True, 0)
        if not hasattr(self, "_placeholder_widgets"):
            self._placeholder_widgets = {}
        self._placeholder_widgets[page_key] = (header, holder, icon_name)

    def _build_help_page(self, container: Gtk.Box) -> None:
        self.help_header = page_header()
        container.pack_start(self.help_header, False, False, 0)
        self.help_cards_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        container.pack_start(self.help_cards_box, False, False, 0)

    def _build_settings_page(self, container: Gtk.Box) -> None:
        vbox = container
        self.icon_page_header = page_header(
            t(self.preferences.language, "nav_icon_settings"),
            t(self.preferences.language, "subtitle"),
        )
        vbox.pack_start(self.icon_page_header, False, False, 0)

        self.title_label = Gtk.Label()
        self.subtitle_label = Gtk.Label()
        self.settings_hint_label = Gtk.Label()

        self.icon_controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.icon_controls_box.get_style_context().add_class("kit-card")
        vbox.pack_start(self.icon_controls_box, False, False, 0)

        self.size_slider, self.size_value_label = self._build_slider_section(
            self.icon_controls_box,
            title_key="icon_size",
            minimum=24,
            maximum=128,
            marks=((36, "tiny"), (48, "small"), (64, "standard"), (96, "large")),
        )
        self.width_slider, self.width_value_label = self._build_slider_section(
            self.icon_controls_box,
            title_key="horizontal_spacing",
            minimum=60,
            maximum=180,
        )
        self.height_slider, self.height_value_label = self._build_slider_section(
            self.icon_controls_box,
            title_key="vertical_spacing",
            minimum=60,
            maximum=180,
        )

        for slider in (self.size_slider, self.width_slider, self.height_slider):
            slider.connect("value-changed", self.on_slider_changed)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_box.set_halign(Gtk.Align.END)

        self.reset_btn = Gtk.Button()
        self.reset_btn.get_style_context().add_class("destructive-action")
        self.reset_btn.connect("clicked", self.on_reset)
        btn_box.pack_start(self.reset_btn, False, False, 0)

        self.apply_btn = Gtk.Button()
        self.apply_btn.get_style_context().add_class("suggested-action")
        self.apply_btn.connect("clicked", self.on_apply)
        btn_box.pack_start(self.apply_btn, False, False, 0)

        self.icon_controls_box.pack_start(btn_box, False, False, 6)

        self.status = Gtk.Label(label="", xalign=0)
        self.status.set_line_wrap(True)
        self.icon_controls_box.pack_start(self.status, False, False, 0)

        self.icon_backend_banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        vbox.pack_start(self.icon_backend_banner_box, True, True, 0)

        if self.backend is None:
            for ctrl in (self.size_slider, self.width_slider, self.height_slider, self.reset_btn, self.apply_btn):
                ctrl.set_sensitive(False)
            self.icon_controls_box.set_no_show_all(True)
            self.icon_controls_box.hide()

    def _build_desktop_entries_page(self, container: Gtk.Box) -> None:
        self.desktop_title_label = Gtk.Label()
        self.desktop_title_label.set_xalign(0)
        container.pack_start(self.desktop_title_label, False, False, 0)

        self.desktop_subtitle_label = Gtk.Label()
        self.desktop_subtitle_label.set_xalign(0)
        self.desktop_subtitle_label.set_line_wrap(True)
        self.desktop_subtitle_label.get_style_context().add_class("dim-label")
        container.pack_start(self.desktop_subtitle_label, False, False, 0)

        content = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        content.set_position(360)
        container.pack_start(content, True, True, 0)

        left_frame = Gtk.Frame()
        left_frame.set_size_request(320, -1)
        content.pack1(left_frame, resize=True, shrink=False)

        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left_box.set_border_width(10)
        left_frame.add(left_box)

        self.desktop_list_title = Gtk.Label()
        self.desktop_list_title.set_xalign(0)
        left_box.pack_start(self.desktop_list_title, False, False, 0)

        self.desktop_list_store = Gtk.ListStore(str, str, str)
        self.desktop_tree = Gtk.TreeView(model=self.desktop_list_store)
        self.desktop_tree.set_headers_visible(False)
        self.desktop_tree.get_selection().connect("changed", self.on_desktop_entry_selected)

        icon_renderer = Gtk.CellRendererPixbuf()
        icon_renderer.set_property("ypad", 4)
        text_renderer = Gtk.CellRendererText()
        text_renderer.set_property("ypad", 5)
        column = Gtk.TreeViewColumn()
        column.pack_start(icon_renderer, False)
        column.add_attribute(icon_renderer, "icon-name", 1)
        column.pack_start(text_renderer, True)
        column.add_attribute(text_renderer, "text", 2)
        self.desktop_tree.append_column(column)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.desktop_tree)
        left_box.pack_start(scroller, True, True, 0)

        self.reload_desktop_btn = Gtk.Button()
        self.reload_desktop_btn.connect("clicked", self.on_reload_desktop_entries)
        left_box.pack_start(self.reload_desktop_btn, False, False, 0)

        right_frame = Gtk.Frame()
        content.pack2(right_frame, resize=True, shrink=False)

        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right_box.set_border_width(10)
        right_frame.add(right_box)

        self.desktop_details_title = Gtk.Label()
        self.desktop_details_title.set_xalign(0)
        right_box.pack_start(self.desktop_details_title, False, False, 0)

        self.desktop_dir_label = Gtk.Label()
        self.desktop_dir_label.set_xalign(0)
        self.desktop_dir_label.set_line_wrap(True)
        self.desktop_dir_label.get_style_context().add_class("dim-label")
        right_box.pack_start(self.desktop_dir_label, False, False, 0)

        self.desktop_icon_preview = Gtk.Image.new_from_icon_name("application-x-desktop", Gtk.IconSize.DIALOG)
        right_box.pack_start(self.desktop_icon_preview, False, False, 0)

        form = Gtk.Grid(column_spacing=14, row_spacing=12)
        right_box.pack_start(form, False, False, 0)

        self.desktop_display_name_label = Gtk.Label()
        self.desktop_display_name_label.set_xalign(0)
        self.desktop_file_name_label = Gtk.Label()
        self.desktop_file_name_label.set_xalign(0)
        self.desktop_icon_label = Gtk.Label()
        self.desktop_icon_label.set_xalign(0)
        self.desktop_exec_label = Gtk.Label()
        self.desktop_exec_label.set_xalign(0)
        self.desktop_comment_label = Gtk.Label()
        self.desktop_comment_label.set_xalign(0)

        self.desktop_display_name_entry = Gtk.Entry()
        self.desktop_display_name_entry.set_hexpand(True)
        self.desktop_file_name_entry = Gtk.Entry()
        self.desktop_file_name_entry.set_hexpand(True)
        self.desktop_icon_entry = Gtk.Entry()
        self.desktop_icon_entry.set_hexpand(True)
        self.desktop_icon_entry.connect("changed", self.on_icon_entry_changed)
        self.desktop_exec_entry = Gtk.Entry()
        self.desktop_exec_entry.set_hexpand(True)
        self.desktop_comment_entry = Gtk.Entry()
        self.desktop_comment_entry.set_hexpand(True)

        form.attach(self.desktop_display_name_label, 0, 0, 1, 1)
        form.attach(self.desktop_display_name_entry, 1, 0, 1, 1)
        form.attach(self.desktop_file_name_label, 0, 1, 1, 1)
        form.attach(self.desktop_file_name_entry, 1, 1, 1, 1)
        form.attach(self.desktop_icon_label, 0, 2, 1, 1)

        icon_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon_row.pack_start(self.desktop_icon_entry, True, True, 0)
        self.desktop_browse_icon_btn = Gtk.Button()
        self.desktop_browse_icon_btn.connect("clicked", self.on_choose_icon)
        icon_row.pack_start(self.desktop_browse_icon_btn, False, False, 0)
        self.desktop_clear_icon_btn = Gtk.Button()
        self.desktop_clear_icon_btn.connect("clicked", self.on_clear_icon)
        icon_row.pack_start(self.desktop_clear_icon_btn, False, False, 0)
        form.attach(icon_row, 1, 2, 1, 1)

        form.attach(self.desktop_exec_label, 0, 3, 1, 1)
        form.attach(self.desktop_exec_entry, 1, 3, 1, 1)
        form.attach(self.desktop_comment_label, 0, 4, 1, 1)
        form.attach(self.desktop_comment_entry, 1, 4, 1, 1)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        right_box.pack_start(button_row, False, False, 0)
        self.desktop_save_btn = Gtk.Button()
        self.desktop_save_btn.connect("clicked", self.on_save_desktop_entry)
        button_row.pack_start(self.desktop_save_btn, False, False, 0)

        self.desktop_status = Gtk.Label()
        self.desktop_status.set_xalign(0)
        self.desktop_status.set_line_wrap(True)
        right_box.pack_start(self.desktop_status, False, False, 0)

    def _build_layouts_page(self, container: Gtk.Box) -> None:
        self.layouts_title_label = Gtk.Label()
        self.layouts_title_label.set_xalign(0)
        container.pack_start(self.layouts_title_label, False, False, 0)

        self.layouts_subtitle_label = Gtk.Label()
        self.layouts_subtitle_label.set_xalign(0)
        self.layouts_subtitle_label.set_line_wrap(True)
        self.layouts_subtitle_label.get_style_context().add_class("dim-label")
        container.pack_start(self.layouts_subtitle_label, False, False, 0)

        self.layouts_list_title = Gtk.Label()
        self.layouts_list_title.set_xalign(0)
        container.pack_start(self.layouts_list_title, False, False, 0)

        self.layouts_store = Gtk.ListStore(str, str, str, int, str)
        self.layouts_tree = Gtk.TreeView(model=self.layouts_store)
        self.layouts_tree.get_selection().connect("changed", self.on_layout_selected)

        columns = [
            (t(self.preferences.language, "layouts_name"), 1, 260, True),
            (t(self.preferences.language, "layouts_saved_at"), 2, 190, False),
            (t(self.preferences.language, "layouts_items"), 3, 100, False),
            (t(self.preferences.language, "layouts_status"), 4, 140, False),
        ]
        for title, model_index, width, expands in columns:
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(title, renderer, text=model_index)
            column.set_resizable(True)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            column.set_fixed_width(width)
            column.set_expand(expands)
            self.layouts_tree.append_column(column)

        layouts_scroller = Gtk.ScrolledWindow()
        layouts_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        layouts_scroller.add(self.layouts_tree)
        container.pack_start(layouts_scroller, True, True, 0)

        self.layouts_meta_label = Gtk.Label()
        self.layouts_meta_label.set_xalign(0)
        self.layouts_meta_label.set_line_wrap(True)
        self.layouts_meta_label.get_style_context().add_class("dim-label")
        container.pack_start(self.layouts_meta_label, False, False, 0)

        button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        button_row.get_style_context().add_class("action-bar")
        container.pack_start(button_row, False, False, 0)

        self.layouts_save_btn = Gtk.Button()
        self.layouts_save_btn.get_style_context().add_class("success-action")
        self.layouts_save_btn.connect("clicked", self.on_save_layout)
        button_row.pack_start(self.layouts_save_btn, False, False, 0)

        self.layouts_restore_btn = Gtk.Button()
        self.layouts_restore_btn.get_style_context().add_class("outline-accent")
        self.layouts_restore_btn.connect("clicked", self.on_restore_layout)
        button_row.pack_start(self.layouts_restore_btn, False, False, 0)

        self.layouts_autoload_btn = Gtk.Button()
        self.layouts_autoload_btn.connect("clicked", self.on_toggle_autoload_layout)
        button_row.pack_start(self.layouts_autoload_btn, False, False, 0)

        self.layouts_rename_btn = Gtk.Button()
        self.layouts_rename_btn.connect("clicked", self.on_rename_layout)
        button_row.pack_start(self.layouts_rename_btn, False, False, 0)

        self.layouts_delete_btn = Gtk.Button()
        self.layouts_delete_btn.get_style_context().add_class("outline-danger")
        self.layouts_delete_btn.connect("clicked", self.on_delete_layout)
        button_row.pack_start(self.layouts_delete_btn, False, False, 0)

        self.layouts_reload_btn = Gtk.Button()
        self.layouts_reload_btn.connect("clicked", self.on_reload_layouts)
        button_row.pack_end(self.layouts_reload_btn, False, False, 0)

        footer_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        container.pack_start(footer_row, False, False, 0)

        self.layouts_count_label = Gtk.Label()
        self.layouts_count_label.set_xalign(0)
        self.layouts_count_label.get_style_context().add_class("dim-label")
        footer_row.pack_start(self.layouts_count_label, False, False, 0)

        self.layouts_startup_label = Gtk.Label()
        self.layouts_startup_label.set_xalign(0)
        self.layouts_startup_label.get_style_context().add_class("dim-label")
        footer_row.pack_start(self.layouts_startup_label, False, False, 18)

        self.layouts_desktop_count_label = Gtk.Label()
        self.layouts_desktop_count_label.set_xalign(1)
        self.layouts_desktop_count_label.get_style_context().add_class("dim-label")
        footer_row.pack_end(self.layouts_desktop_count_label, False, False, 0)

        self.layouts_status = Gtk.Label()
        self.layouts_status.set_xalign(0)
        self.layouts_status.set_line_wrap(True)
        container.pack_start(self.layouts_status, False, False, 0)

    def _build_applications_page(self, container: Gtk.Box) -> None:
        self.applications_title_label = Gtk.Label()
        self.applications_title_label.set_xalign(0)
        container.pack_start(self.applications_title_label, False, False, 0)

        self.applications_subtitle_label = Gtk.Label()
        self.applications_subtitle_label.set_xalign(0)
        self.applications_subtitle_label.set_line_wrap(True)
        self.applications_subtitle_label.get_style_context().add_class("dim-label")
        container.pack_start(self.applications_subtitle_label, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        container.pack_start(toolbar, False, False, 0)

        search_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        toolbar.pack_start(search_row, False, False, 0)

        self.applications_search_entry = Gtk.SearchEntry()
        self.applications_search_entry.set_hexpand(True)
        self.applications_search_entry.connect("search-changed", self.on_applications_search_changed)
        search_row.pack_start(self.applications_search_entry, True, True, 0)

        self.applications_refresh_btn = Gtk.Button()
        self.applications_refresh_btn.connect("clicked", self.on_reload_applications)
        search_row.pack_start(self.applications_refresh_btn, False, False, 0)

        self.applications_check_updates_btn = Gtk.Button()
        self.applications_check_updates_btn.set_no_show_all(True)
        self.applications_check_updates_btn.hide()

        self.applications_update_all_btn = Gtk.Button()
        self.applications_update_all_btn.set_no_show_all(True)
        self.applications_update_all_btn.hide()

        self.applications_export_btn = Gtk.Button(
            label="Envanteri Dışa Aktar" if self.preferences.language == "tr" else "Export Inventory"
        )
        self.applications_export_btn.connect("clicked", self.on_export_applications_inventory)
        search_row.pack_start(self.applications_export_btn, False, False, 0)

        self.applications_sourcedock_btn = Gtk.Button(
            label="SourceDock'ta Aç" if self.preferences.language == "tr" else "Open in SourceDock"
        )
        self.applications_sourcedock_btn.get_style_context().add_class("suggested-action")
        self.applications_sourcedock_btn.set_sensitive(bool(find_sourcedock_binary()))
        self.applications_sourcedock_btn.connect("clicked", self.on_open_selected_in_sourcedock)
        search_row.pack_start(self.applications_sourcedock_btn, False, False, 0)

        self.applications_sd_updates_btn = Gtk.Button(
            label="Güncellemeler (SourceDock)" if self.preferences.language == "tr" else "Updates (SourceDock)"
        )
        self.applications_sd_updates_btn.set_sensitive(bool(find_sourcedock_binary()))
        self.applications_sd_updates_btn.connect("clicked", lambda _b: open_sourcedock_updates())
        search_row.pack_start(self.applications_sd_updates_btn, False, False, 0)

        filter_row = Gtk.FlowBox()
        filter_row.set_selection_mode(Gtk.SelectionMode.NONE)
        filter_row.set_column_spacing(6)
        filter_row.set_row_spacing(6)
        filter_row.set_max_children_per_line(10)
        toolbar.pack_start(filter_row, False, False, 0)
        for source in ("all", "updates", SOURCE_APT, SOURCE_FLATPAK, SOURCE_SNAP, SOURCE_APPIMAGE):
            button = Gtk.ToggleButton()
            button.get_style_context().add_class("filter-chip")
            button.connect("toggled", self.on_application_filter_toggled, source)
            filter_row.add(button)
            self.application_filter_buttons[source] = button
        self.application_filter_buttons["all"].set_active(True)

        self.applications_summary_label = Gtk.Label()
        self.applications_summary_label.set_xalign(0)
        self.applications_summary_label.get_style_context().add_class("dim-label")
        container.pack_start(self.applications_summary_label, False, False, 0)

        # TreeView store
        self.applications_store = Gtk.ListStore(
            GdkPixbuf.Pixbuf,     # _AC_ICON
            str,                   # _AC_NAME
            str,                   # _AC_SOURCE
            str,                   # _AC_VERSION
            int,                   # _AC_SIZE_KIB
            str,                   # _AC_SIZE_STR
            str,                   # _AC_LAST_UPDATED
            str,                   # _AC_LOCATION
            GObject.TYPE_PYOBJECT, # _AC_APP
        )

        self.applications_tree = Gtk.TreeView(model=self.applications_store)
        self.applications_tree.set_headers_visible(True)
        self.applications_tree.set_activate_on_single_click(False)
        self.applications_tree.set_enable_search(False)
        self.applications_tree.set_rubber_banding(False)
        self.applications_tree.get_style_context().add_class("applications-tree")
        self.applications_tree.connect("row-activated", self.on_application_tree_activated)
        self.applications_tree.connect("button-press-event", self.on_application_tree_button_press)

        selection = self.applications_tree.get_selection()
        selection.set_mode(Gtk.SelectionMode.SINGLE)
        selection.connect("changed", self.on_application_selection_changed)

        # Column: App (icon + name)
        app_col = Gtk.TreeViewColumn()
        self.applications_tree_col_app = app_col
        icon_renderer = Gtk.CellRendererPixbuf()
        icon_renderer.set_property("xpad", 4)
        icon_renderer.set_property("ypad", 3)
        icon_renderer.set_fixed_size(34, 34)
        name_renderer = Gtk.CellRendererText()
        name_renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        app_col.pack_start(icon_renderer, False)
        app_col.pack_start(name_renderer, True)
        app_col.add_attribute(icon_renderer, "pixbuf", _AC_ICON)
        app_col.add_attribute(name_renderer, "text", _AC_NAME)
        app_col.set_sort_column_id(_AC_NAME)
        app_col.set_resizable(True)
        app_col.set_expand(True)
        app_col.set_min_width(180)
        self.applications_tree.append_column(app_col)

        # Column: Source
        source_renderer = Gtk.CellRendererText()
        source_col = Gtk.TreeViewColumn()
        self.applications_tree_col_source = source_col
        source_col.pack_start(source_renderer, True)
        source_col.add_attribute(source_renderer, "text", _AC_SOURCE)
        source_col.set_sort_column_id(_AC_SOURCE)
        source_col.set_resizable(True)
        source_col.set_fixed_width(90)
        self.applications_tree.append_column(source_col)

        # Column: Version
        version_renderer = Gtk.CellRendererText()
        version_renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        version_col = Gtk.TreeViewColumn()
        self.applications_tree_col_version = version_col
        version_col.pack_start(version_renderer, True)
        version_col.add_attribute(version_renderer, "text", _AC_VERSION)
        version_col.set_sort_column_id(_AC_VERSION)
        version_col.set_resizable(True)
        version_col.set_fixed_width(100)
        self.applications_tree.append_column(version_col)

        # Column: Size
        size_renderer = Gtk.CellRendererText()
        size_col = Gtk.TreeViewColumn()
        self.applications_tree_col_size = size_col
        size_col.pack_start(size_renderer, True)
        size_col.add_attribute(size_renderer, "text", _AC_SIZE_STR)
        size_col.set_sort_column_id(_AC_SIZE_KIB)
        size_col.set_resizable(True)
        size_col.set_fixed_width(90)
        self.applications_tree.append_column(size_col)

        # Column: Last Updated
        date_renderer = Gtk.CellRendererText()
        date_col = Gtk.TreeViewColumn()
        self.applications_tree_col_date = date_col
        date_col.pack_start(date_renderer, True)
        date_col.add_attribute(date_renderer, "text", _AC_LAST_UPDATED)
        date_col.set_sort_column_id(_AC_LAST_UPDATED)
        date_col.set_resizable(True)
        date_col.set_fixed_width(130)
        self.applications_tree.append_column(date_col)

        # Column: Location
        location_renderer = Gtk.CellRendererText()
        location_renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        location_col = Gtk.TreeViewColumn()
        self.applications_tree_col_location = location_col
        location_col.pack_start(location_renderer, True)
        location_col.add_attribute(location_renderer, "text", _AC_LOCATION)
        location_col.set_sort_column_id(_AC_LOCATION)
        location_col.set_resizable(True)
        location_col.set_expand(True)
        location_col.set_min_width(120)
        self.applications_tree.append_column(location_col)

        applications_scroller = Gtk.ScrolledWindow()
        applications_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        applications_scroller.add(self.applications_tree)
        container.pack_start(applications_scroller, True, True, 0)

        # Action bar below tree
        action_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        action_bar.get_style_context().add_class("action-bar")
        container.pack_start(action_bar, False, False, 0)

        self.applications_launch_btn = Gtk.Button()
        self.applications_launch_btn.connect("clicked", lambda _b: self._on_selected_app_action(self.on_launch_application))
        action_bar.pack_start(self.applications_launch_btn, False, False, 0)

        self.applications_action_update_btn = Gtk.Button()
        self.applications_action_update_btn.connect("clicked", lambda _b: self._on_selected_app_action(self.on_update_application))
        action_bar.pack_start(self.applications_action_update_btn, False, False, 0)

        self.applications_action_location_btn = Gtk.Button()
        self.applications_action_location_btn.connect("clicked", lambda _b: self._on_selected_app_action(self.on_open_application_location))
        action_bar.pack_start(self.applications_action_location_btn, False, False, 0)

        self.applications_action_remove_btn = Gtk.Button()
        self.applications_action_remove_btn.get_style_context().add_class("outline-danger")
        self.applications_action_remove_btn.connect("clicked", lambda _b: self._on_selected_app_action(self.on_remove_application))
        action_bar.pack_start(self.applications_action_remove_btn, False, False, 0)

        # All action bar buttons start disabled
        for btn in (self.applications_launch_btn, self.applications_action_update_btn,
                    self.applications_action_location_btn, self.applications_action_remove_btn):
            btn.set_sensitive(False)

        self.applications_diagnostics_expander = Gtk.Expander()
        self.applications_diagnostics_expander.get_style_context().add_class("diagnostics-expander")
        diagnostics_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        diagnostics_box.set_border_width(8)
        self.applications_diagnostics_label = Gtk.Label()
        self.applications_diagnostics_label.set_xalign(0)
        self.applications_diagnostics_label.set_line_wrap(True)
        self.applications_diagnostics_label.get_style_context().add_class("dim-label")
        diagnostics_box.pack_start(self.applications_diagnostics_label, False, False, 0)
        self.applications_diagnostics_list = Gtk.ListBox()
        self.applications_diagnostics_list.set_selection_mode(Gtk.SelectionMode.NONE)
        diagnostics_box.pack_start(self.applications_diagnostics_list, False, False, 0)
        self.applications_diagnostics_expander.add(diagnostics_box)
        container.pack_start(self.applications_diagnostics_expander, False, False, 0)

        self.applications_status = Gtk.Label()
        self.applications_status.set_xalign(0)
        self.applications_status.set_line_wrap(True)
        container.pack_start(self.applications_status, False, False, 0)

    def _build_slider_section(
        self,
        parent: Gtk.Box,
        title_key: str,
        minimum: int,
        maximum: int,
        marks: tuple[tuple[int, str], ...] = (),
    ):
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)

        title_label = Gtk.Label()
        title_label.set_halign(Gtk.Align.START)
        header.pack_start(title_label, True, True, 0)

        value_label = Gtk.Label(label="")
        value_label.set_halign(Gtk.Align.END)
        header.pack_end(value_label, False, False, 0)

        section.pack_start(header, False, False, 0)

        controls_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        minus_button = Gtk.Button(label="−")
        minus_button.get_style_context().add_class("mini-adjust")
        minus_button.connect("clicked", self.on_adjust_slider, title_key, -1)
        controls_row.pack_start(minus_button, False, False, 0)

        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, minimum, maximum, 1)
        slider.set_draw_value(False)
        controls_row.pack_start(slider, True, True, 0)

        plus_button = Gtk.Button(label="+")
        plus_button.get_style_context().add_class("mini-adjust")
        plus_button.connect("clicked", self.on_adjust_slider, title_key, 1)
        controls_row.pack_start(plus_button, False, False, 0)

        section.pack_start(controls_row, False, False, 0)

        parent.pack_start(section, False, False, 0)
        slider._title_key = title_key
        slider._marks = marks
        slider._title_label = title_label
        return slider, value_label

    def _apply_theme(self) -> None:
        apply_studio_theme(
            self.css_provider,
            self.preferences.theme,
            getattr(self.preferences, "scale", "100"),
        )

    def _save_preferences(self) -> None:
        self.preferences_store.save(self.preferences)

    def _set_desktop_status(self, message: str, color: str) -> None:
        safe_message = GLib.markup_escape_text(message)
        self.desktop_status.set_markup(f'<span foreground="{color}">{safe_message}</span>')

    def _set_layout_status(self, message: str, color: str) -> None:
        safe_message = GLib.markup_escape_text(message)
        self.layouts_status.set_markup(f'<span foreground="{color}">{safe_message}</span>')

    def _set_applications_status(self, message: str, color: str) -> None:
        safe_message = GLib.markup_escape_text(message)
        self.applications_status.set_markup(f'<span foreground="{color}">{safe_message}</span>')

    def _application_source_label(self, source: str) -> str:
        key = f"applications_source_{source}"
        return t(self.preferences.language, key)

    def _application_error_message(self, message: str) -> str:
        if message == "Manual update required":
            return t(self.preferences.language, "applications_manual_update_required")
        if "dpkg" in message.lower() and ("configure -a" in message or "kesintiye" in message.lower()):
            return t(self.preferences.language, "applications_dpkg_interrupted")
        if "/var/lib/apt/lists/lock" in message or "kilitlenemiyor" in message.lower() or "could not get lock" in message.lower():
            return t(self.preferences.language, "applications_apt_locked")
        if "lock-frontend" in message.lower() or "kilidi alınamadı" in message.lower() or "önbellek kilidi" in message.lower():
            return t(self.preferences.language, "applications_apt_locked")
        return translate_backend_message(self.preferences.language, message)

    def _format_application_size(self, kib: int | None) -> str:
        if kib is None:
            return ""
        if kib >= 1024 * 1024:
            return f"{kib / (1024 * 1024):.1f} GB"
        if kib >= 1024:
            return f"{kib / 1024:.1f} MB"
        return f"{kib} KB"

    def _filtered_application_items(self) -> list[UnifiedApplication]:
        query = self.application_search_text.strip().lower()
        selected_source = self.application_filter_source
        items = []
        for application in self.applications:
            haystack = " ".join(
                (
                    application.name,
                    application.category,
                    application.source,
                    application.version,
                )
            ).lower()
            if query and query not in haystack:
                continue
            if selected_source == "updates":
                if not application.update_available:
                    continue
            elif selected_source != "all" and application.source != selected_source:
                continue
            items.append(application)

        items.sort(key=lambda item: item.name.lower())
        return items

    def _render_applications_list(self) -> None:
        if not hasattr(self, "applications_store"):
            return

        self.applications_store.clear()
        items = self._filtered_application_items()
        self.filtered_applications = items

        for application in items:
            pixbuf = self._get_app_pixbuf(application)
            size_str = self._format_application_size(application.installed_size_kib) or ""
            location = application.install_path or application.desktop_file or application.executable
            source_label = self._application_source_label(application.source)
            if application.update_available:
                source_label += " ↑"
            self.applications_store.append([
                pixbuf,
                application.name,
                source_label,
                application.version,
                application.installed_size_kib or 0,
                size_str,
                application.last_updated,
                location,
                application,
            ])

        total = len(self.applications)
        shown = len(items)
        self.applications_summary_label.set_text(
            t(self.preferences.language, "applications_count_summary").format(count=shown, total=total)
        )

        if not items:
            if self.applications:
                self.applications_summary_label.set_text(t(self.preferences.language, "applications_no_results"))
            else:
                self.applications_summary_label.set_text(t(self.preferences.language, "applications_empty"))

        self._render_application_diagnostics()
        self._set_application_controls_sensitive(not self.applications_busy)
        self.on_application_selection_changed(self.applications_tree.get_selection())

    _icon_pixbuf_cache: dict[str, GdkPixbuf.Pixbuf | None] = {}

    def _get_app_pixbuf(self, application: UnifiedApplication) -> GdkPixbuf.Pixbuf | None:
        cache_key = application.icon or ""
        if cache_key in self._icon_pixbuf_cache:
            return self._icon_pixbuf_cache[cache_key]
        size = 24
        pixbuf = None
        if application.icon and os.path.exists(application.icon):
            try:
                raw = GdkPixbuf.Pixbuf.new_from_file_at_scale(application.icon, size, size, True)
                pixbuf = self._center_pixbuf(raw, size)
            except Exception:
                pass
        if pixbuf is None:
            theme = Gtk.IconTheme.get_default()
            for icon_name in (application.icon or "", "application-x-executable"):
                if not icon_name:
                    continue
                try:
                    pixbuf = theme.load_icon(icon_name, size, Gtk.IconLookupFlags.FORCE_SIZE)
                    break
                except Exception:
                    pass
        self._icon_pixbuf_cache[cache_key] = pixbuf
        return pixbuf

    def _center_pixbuf(self, pixbuf: GdkPixbuf.Pixbuf, size: int) -> GdkPixbuf.Pixbuf:
        if pixbuf.get_width() == size and pixbuf.get_height() == size:
            return pixbuf
        canvas = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, size, size)
        canvas.fill(0x00000000)
        width = min(size, pixbuf.get_width())
        height = min(size, pixbuf.get_height())
        pixbuf.copy_area(
            0,
            0,
            width,
            height,
            canvas,
            max(0, (size - width) // 2),
            max(0, (size - height) // 2),
        )
        return canvas

    def _render_application_diagnostics(self) -> None:
        for row in self.applications_diagnostics_list.get_children():
            self.applications_diagnostics_list.remove(row)

        issue_count = len(self.application_issues)
        provider_count = len(self.application_provider_errors)
        self.applications_diagnostics_label.set_text(
            t(self.preferences.language, "applications_diagnostics_summary").format(
                issues=issue_count,
                providers=provider_count,
            )
        )

        for issue in self.application_issues[:8]:
            row = Gtk.ListBoxRow()
            label = Gtk.Label()
            label.set_xalign(0)
            label.set_line_wrap(True)
            detail = f"{issue.title}: {issue.detail}" if issue.detail else issue.title
            label.set_text(detail)
            row.add(label)
            self.applications_diagnostics_list.add(row)

        for error in self.application_provider_errors[:4]:
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=error)
            label.set_xalign(0)
            label.set_line_wrap(True)
            row.add(label)
            self.applications_diagnostics_list.add(row)
        self.applications_diagnostics_list.show_all()

    def _set_application_controls_sensitive(self, enabled: bool) -> None:
        sensitive = enabled and not self.applications_loading
        for widget in (
            self.applications_refresh_btn,
            self.applications_check_updates_btn,
            self.applications_update_all_btn,
        ):
            widget.set_sensitive(sensitive)
        self.applications_update_all_btn.set_sensitive(sensitive and bool(self.applications))
        # Re-evaluate selection-dependent buttons
        if hasattr(self, "applications_tree"):
            self.on_application_selection_changed(self.applications_tree.get_selection())

    def _refresh_texts(self) -> None:
        language = self.preferences.language
        self.header.set_title("Desktop Studio")
        self.sidebar_toggle.set_tooltip_text(t(language, "sidebar_toggle_tooltip"))
        self.sidebar_toggle.get_accessible().set_name(t(language, "sidebar_toggle_tooltip"))

        for group_key, items in NAV_GROUPS:
            if group_key in self._nav_group_labels:
                self._nav_group_labels[group_key].set_text(t(language, group_key))
            for item in items:
                if item.key in self._nav_labels:
                    text = t(language, item.label_key)
                    self._nav_labels[item.key].set_text(text)
                    btn = self._nav_buttons.get(item.key)
                    if btn is not None:
                        btn.set_tooltip_text(text)
                        btn.get_accessible().set_name(text)

        for item in FOOTER_ITEMS:
            if item.key in self._nav_labels:
                text = t(language, item.label_key)
                self._nav_labels[item.key].set_text(text)
                btn = self.footer_settings_btn if item.key == "settings" else self._nav_buttons.get(item.key)
                if btn is not None:
                    btn.set_tooltip_text(text)
                    btn.get_accessible().set_name(text)

        self.overview_header.set_texts(t(language, "overview_title"), t(language, "overview_subtitle"))
        for child in self.overview_warning_box.get_children():
            self.overview_warning_box.remove(child)
        if self.backend is None:
            self.overview_warning_box.pack_start(
                inline_banner(
                    t(language, "icon_backend_unavailable_body"),
                    role="warning",
                    title=t(language, "icon_backend_unavailable_title"),
                    language=language,
                ),
                False,
                False,
                0,
            )
            self.overview_warning_box.show_all()

        if hasattr(self, "overview_cards"):
            pass

        for child in self.icon_backend_banner_box.get_children():
            self.icon_backend_banner_box.remove(child)
        if self.backend is None:
            self.icon_backend_banner_box.pack_start(
                empty_state(
                    t(language, "icon_backend_unavailable_title"),
                    t(language, "icon_backend_unavailable_body"),
                    icon_name="preferences-desktop-display-symbolic",
                ),
                True,
                True,
                0,
            )
            self.icon_backend_banner_box.show_all()

        for page_key, (header, holder, icon_name) in getattr(self, "_placeholder_widgets", {}).items():
            header.set_texts(t(language, f"{page_key}_title"), t(language, f"{page_key}_subtitle"))
            for child in holder.get_children():
                holder.remove(child)
            holder.pack_start(
                empty_state(
                    t(language, f"{page_key}_placeholder_title"),
                    t(language, f"{page_key}_placeholder_desc"),
                    icon_name=icon_name,
                ),
                True,
                True,
                0,
            )
            holder.show_all()

        self.help_header.set_texts(t(language, "help_title"), t(language, "help_subtitle"))
        for child in self.help_cards_box.get_children():
            self.help_cards_box.remove(child)
        for title_k, val, icon_n in (
            ("help_version", APP_VERSION, "dialog-information-symbolic"),
            ("help_license", "MIT License", "text-x-generic-symbolic"),
            ("help_repo", "https://github.com/aliafacan/zorin-desktop-studio", "folder-remote-symbolic"),
            ("help_cli", "--restore-startup-layout, --watch-desktop", "utilities-terminal-symbolic"),
        ):
            self.help_cards_box.pack_start(
                info_row(t(language, title_k), val, icon_name=icon_n),
                False,
                False,
                0,
            )
        self.help_cards_box.show_all()

        self.set_title("Desktop Studio")
        if hasattr(self, "icon_page_header"):
            self.icon_page_header.set_texts(t(language, "nav_icon_settings"), t(language, "subtitle"))
        self.title_label.set_markup(f'<span size="large" weight="bold">{t(language, "nav_icon_settings")}</span>')
        self.subtitle_label.set_text(t(language, "subtitle"))
        self.settings_hint_label.set_text("")
        self.reset_btn.set_label(f" {t(language, 'reset')} ")
        self.apply_btn.set_label(f" {t(language, 'apply')} ")
        self._refresh_slider_titles()
        self.desktop_title_label.set_markup(f'<span size="large" weight="bold">{t(language, "desktop_entries_title")}</span>')
        self.desktop_subtitle_label.set_text(t(language, "desktop_entries_subtitle"))
        self.desktop_list_title.set_markup(f"<b>{t(language, 'desktop_list')}</b>")
        self.desktop_details_title.set_markup(f"<b>{t(language, 'desktop_details')}</b>")
        self.desktop_dir_label.set_text(f"{t(language, 'desktop_path')}: {self.desktop_store.desktop_dir}")
        self.desktop_display_name_label.set_markup(f"<b>{t(language, 'desktop_display_name')}</b>")
        self.desktop_file_name_label.set_markup(f"<b>{t(language, 'desktop_file_name')}</b>")
        self.desktop_icon_label.set_markup(f"<b>{t(language, 'desktop_icon')}</b>")
        self.desktop_exec_label.set_markup(f"<b>{t(language, 'desktop_exec')}</b>")
        self.desktop_comment_label.set_markup(f"<b>{t(language, 'desktop_comment')}</b>")
        self.desktop_browse_icon_btn.set_label(t(language, "desktop_browse_icon"))
        self.desktop_clear_icon_btn.set_label(t(language, "desktop_icon_clear"))
        self.desktop_save_btn.set_label(t(language, "desktop_save"))
        self.reload_desktop_btn.set_label(t(language, "desktop_reload"))
        self.layouts_title_label.set_markup(f'<span size="large" weight="bold">{t(language, "layouts_title")}</span>')
        self.layouts_subtitle_label.set_text(t(language, "layouts_subtitle"))
        self.layouts_list_title.set_markup(f"<b>{t(language, 'layouts_list')}</b>")
        if self.selected_layout_key:
            record = self.layout_store.get_layout(self.selected_layout_key)
            if record is not None:
                self.layouts_meta_label.set_text(
                    t(language, "layouts_selection_summary").format(
                        name=record.name,
                        saved_at=record.saved_at,
                        count=record.item_count,
                    )
                )
        else:
            self.layouts_meta_label.set_text(f"{t(language, 'layouts_path')}: {self.layout_store.save_path}")
        self.layouts_save_btn.set_label(t(language, "layouts_save"))
        self.layouts_restore_btn.set_label(t(language, "layouts_restore"))
        self.layouts_autoload_btn.set_label(self._autoload_button_label())
        self.layouts_rename_btn.set_label(t(language, "layouts_rename"))
        self.layouts_delete_btn.set_label(t(language, "layouts_delete"))
        self.layouts_reload_btn.set_label(t(language, "menu_refresh_layouts"))
        self.layouts_desktop_count_label.set_text(t(language, "layouts_desktop_summary").format(count=self.desktop_item_count))
        self.layouts_startup_label.set_text(self._startup_summary_text())
        self.applications_refresh_btn.set_label(t(language, "applications_refresh"))
        self.applications_check_updates_btn.set_label(t(language, "applications_check_updates"))
        self.applications_update_all_btn.set_label(t(language, "applications_update_all"))
        self.applications_title_label.set_markup(f'<span size="large" weight="bold">{t(language, "applications_title")}</span>')
        self.applications_subtitle_label.set_text(t(language, "applications_subtitle"))
        self.applications_search_entry.set_placeholder_text(t(language, "applications_search_placeholder"))
        # Column headers
        self.applications_tree_col_app.set_title(t(language, "applications_col_app"))
        self.applications_tree_col_source.set_title(t(language, "applications_col_source"))
        self.applications_tree_col_version.set_title(t(language, "applications_col_version"))
        self.applications_tree_col_size.set_title(t(language, "applications_col_size"))
        self.applications_tree_col_date.set_title(t(language, "applications_col_date"))
        self.applications_tree_col_location.set_title(t(language, "applications_col_location"))
        # Action bar
        self.applications_launch_btn.set_label(t(language, "applications_launch"))
        self.applications_action_update_btn.set_label(t(language, "applications_update"))
        self.applications_action_location_btn.set_label(t(language, "applications_open_location"))
        self.applications_action_remove_btn.set_label(t(language, "applications_remove"))
        self.applications_diagnostics_expander.set_label(t(language, "applications_diagnostics"))
        # Filter chips
        for source, button in self.application_filter_buttons.items():
            button.set_label(self._application_source_label(source))
        self._render_applications_list()
        if not self.selected_desktop_path:
            self._set_desktop_status(t(language, "desktop_select_hint"), "#666666")
        if not self.selected_layout_key:
            self._set_layout_status(t(language, "layouts_hint"), "#666666")
        self.reload_desktop_entries(preserve_selection=True)
        self.reload_layouts(preserve_selection=True)
        if hasattr(self, "startup_page"):
            self.startup_page.refresh_texts()
        if hasattr(self, "services_page"):
            self.services_page.refresh_texts()
        if hasattr(self, "diagnostics_page"):
            self.diagnostics_page.refresh_texts()
        if hasattr(self, "profiles_page"):
            self.profiles_page.refresh_texts()
        if hasattr(self, "history_page"):
            self.history_page.refresh_texts()
        self.refresh_overview_metrics()

    def _refresh_slider_titles(self) -> None:
        for slider in (self.size_slider, self.width_slider, self.height_slider):
            slider._title_label.set_markup(f"<b>{t(self.preferences.language, slider._title_key)}</b>")
            self._refresh_slider_marks(slider)

    def _refresh_slider_marks(self, slider: Gtk.Scale) -> None:
        clear_marks = getattr(slider, "clear_marks", None)
        if callable(clear_marks):
            clear_marks()
        for position, label_key in slider._marks:
            slider.add_mark(position, Gtk.PositionType.BOTTOM, t(self.preferences.language, label_key))

    def _set_desktop_form_enabled(self, enabled: bool) -> None:
        for widget in (
            self.desktop_display_name_entry,
            self.desktop_file_name_entry,
            self.desktop_icon_entry,
            self.desktop_exec_entry,
            self.desktop_comment_entry,
            self.desktop_browse_icon_btn,
            self.desktop_clear_icon_btn,
            self.desktop_save_btn,
        ):
            widget.set_sensitive(enabled)

    def _set_layout_form_enabled(self, enabled: bool) -> None:
        for widget in (
            self.layouts_restore_btn,
            self.layouts_autoload_btn,
            self.layouts_rename_btn,
            self.layouts_delete_btn,
        ):
            widget.set_sensitive(enabled)

    def _default_layout_name(self) -> str:
        stamp = datetime.now().strftime("%d.%m %H:%M")
        return t(self.preferences.language, "layouts_save_dialog_default").format(stamp=stamp)

    def _startup_summary_text(self) -> str:
        key = self.preferences.startup_layout_key
        if not key:
            return t(self.preferences.language, "layouts_startup_summary_none")
        record = self.layout_store.get_layout(key)
        if record is None:
            return t(self.preferences.language, "layouts_startup_summary_none")
        return t(self.preferences.language, "layouts_startup_summary").format(name=record.name)

    def _autoload_button_label(self) -> str:
        if self.selected_layout_key and self.preferences.startup_layout_key == self.selected_layout_key:
            return t(self.preferences.language, "layouts_autoload_disable")
        return t(self.preferences.language, "layouts_autoload")

    def _fill_desktop_form(self, entry: DesktopEntryInfo) -> None:
        self.selected_desktop_path = entry.path
        self.desktop_display_name_entry.set_text(entry.display_name)
        self.desktop_file_name_entry.set_text(entry.file_name)
        self.desktop_icon_entry.set_text(entry.icon)
        self.desktop_exec_entry.set_text(entry.exec_command)
        self.desktop_comment_entry.set_text(entry.comment)
        self._update_icon_preview(entry.icon)
        self._set_desktop_form_enabled(True)

    def _clear_desktop_form(self) -> None:
        self.selected_desktop_path = None
        self.desktop_display_name_entry.set_text("")
        self.desktop_file_name_entry.set_text("")
        self.desktop_icon_entry.set_text("")
        self.desktop_exec_entry.set_text("")
        self.desktop_comment_entry.set_text("")
        self._update_icon_preview("")
        self._set_desktop_form_enabled(False)

    def _fill_layout_details(self, record: LayoutRecord) -> None:
        self.selected_layout_key = record.key
        self.layouts_meta_label.set_text(
            t(self.preferences.language, "layouts_selection_summary").format(
                name=record.name,
                saved_at=record.saved_at,
                count=record.item_count,
            )
        )
        self.layouts_autoload_btn.set_label(self._autoload_button_label())
        self._set_layout_form_enabled(True)

    def _clear_layout_details(self) -> None:
        self.selected_layout_key = None
        self.layouts_meta_label.set_text(f"{t(self.preferences.language, 'layouts_path')}: {self.layout_store.save_path}")
        self.layouts_autoload_btn.set_label(self._autoload_button_label())
        self._set_layout_form_enabled(False)

    def _update_icon_preview(self, icon_value: str) -> None:
        icon_value = icon_value.strip()
        if icon_value and os.path.exists(icon_value):
            self.desktop_icon_preview.set_from_file(icon_value)
            return
        if icon_value:
            self.desktop_icon_preview.set_from_icon_name(icon_value, Gtk.IconSize.DIALOG)
            return
        self.desktop_icon_preview.set_from_icon_name("application-x-desktop", Gtk.IconSize.DIALOG)

    def reload_desktop_entries(self, preserve_selection: bool = False) -> None:
        selected_path = self.selected_desktop_path if preserve_selection else None
        self.desktop_list_store.clear()
        entries = self.desktop_store.list_entries()
        self.desktop_item_count = len(entries)
        self.layouts_desktop_count_label.set_text(
            t(self.preferences.language, "layouts_desktop_summary").format(count=self.desktop_item_count)
        )

        if not entries:
            self._clear_desktop_form()
            self._set_desktop_status(t(self.preferences.language, "desktop_empty"), "#cc7a00")
            return

        first_path = None
        target_iter = None
        for entry in entries:
            icon_name = entry.icon if entry.icon and not os.path.exists(entry.icon) else "application-x-desktop"
            tree_iter = self.desktop_list_store.append([entry.path, icon_name, entry.display_name])
            if first_path is None:
                first_path = entry.path
            if selected_path and entry.path == selected_path:
                target_iter = tree_iter

        selection = self.desktop_tree.get_selection()
        if target_iter is not None:
            selection.select_iter(target_iter)
        elif first_path is not None:
            selection.select_path(Gtk.TreePath.new_from_indices([0]))
        self._set_desktop_status(t(self.preferences.language, "desktop_select_hint"), "#666666")

    def reload_layouts(self, preserve_selection: bool = False) -> None:
        selected_key = self.selected_layout_key if preserve_selection else None
        self.layouts_store.clear()
        records = self.layout_store.load_all()

        for column, key in enumerate(("layouts_name", "layouts_saved_at", "layouts_items", "layouts_status"), start=0):
            tree_column = self.layouts_tree.get_column(column)
            if tree_column is not None:
                tree_column.set_title(t(self.preferences.language, key))

        if not records:
            self._clear_layout_details()
            self.layouts_count_label.set_text(t(self.preferences.language, "layouts_count_summary").format(count=0))
            self.layouts_startup_label.set_text(self._startup_summary_text())
            self._set_layout_status(t(self.preferences.language, "layouts_empty"), "#cc7a00")
            return

        target_iter = None
        for record in records:
            tree_iter = self.layouts_store.append(
                [record.key, record.name, record.saved_at, record.item_count, t(self.preferences.language, "layouts_ready")]
            )
            if selected_key and record.key == selected_key:
                target_iter = tree_iter

        self.layouts_count_label.set_text(t(self.preferences.language, "layouts_count_summary").format(count=len(records)))
        self.layouts_startup_label.set_text(self._startup_summary_text())

        selection = self.layouts_tree.get_selection()
        if target_iter is not None:
            selection.select_iter(target_iter)
        else:
            selection.select_path(Gtk.TreePath.new_from_indices([0]))
        self._set_layout_status(t(self.preferences.language, "layouts_hint"), "#666666")

    def _slider_for_key(self, title_key: str) -> Gtk.Scale:
        slider_map = {
            "icon_size": self.size_slider,
            "horizontal_spacing": self.width_slider,
            "vertical_spacing": self.height_slider,
        }
        return slider_map[title_key]

    def _step_slider(self, slider: Gtk.Scale, delta: int) -> None:
        adjustment = slider.get_adjustment()
        step = int(adjustment.get_step_increment()) or 1
        lower = int(adjustment.get_lower())
        upper = int(adjustment.get_upper())
        next_value = int(slider.get_value()) + (delta * step)
        slider.set_value(max(lower, min(upper, next_value)))

    def _set_slider_values(self, values: IconValues) -> None:
        self.is_updating_sliders = True
        self.size_slider.set_value(values.size)
        self.width_slider.set_value(values.width)
        self.height_slider.set_value(values.height)
        self.is_updating_sliders = False

    def _current_values(self) -> IconValues:
        return IconValues(
            size=int(self.size_slider.get_value()),
            width=int(self.width_slider.get_value()),
            height=int(self.height_slider.get_value()),
        )

    def _update_value_labels(self) -> None:
        values = self._current_values()
        self.size_value_label.set_text(f"{values.size} px")
        self.width_value_label.set_text(f"{values.width} px")
        self.height_value_label.set_text(f"{values.height} px")

    def _set_status(self, message: str, color: str) -> None:
        safe_message = GLib.markup_escape_text(message)
        self.status.set_markup(f'<span foreground="{color}">{safe_message}</span>')

    def _schedule_preview(self) -> None:
        if self.preview_source_id is not None:
            GLib.source_remove(self.preview_source_id)
        self.preview_source_id = GLib.timeout_add(PREVIEW_DEBOUNCE_MS, self._run_live_preview)
        self._set_status(t(self.preferences.language, "status_preview_pending"), "#666666")

    def _run_live_preview(self):
        self.preview_source_id = None
        values = self._current_values()

        if self._preview_matches_revert_state(values):
            self.has_unsaved_preview = False
            self.last_preview_state = self.revert_state
            self._set_status(t(self.preferences.language, "status_saved_state"), "#666666")
            return False

        if not self._run_with_auth_retry(lambda: self.backend.preview(values)):
            return False

        self.last_preview_state = SessionState(
            active_setting=CUSTOM_SETTING,
            custom_values=values,
            effective_values=values,
        )
        self.has_unsaved_preview = True
        self._set_status(t(self.preferences.language, "status_preview_done"), "#1f7a1f")
        return False

    def _flush_preview(self) -> None:
        if self.preview_source_id is not None:
            GLib.source_remove(self.preview_source_id)
            self.preview_source_id = None
            self._run_live_preview()

    def _preview_matches_revert_state(self, values: IconValues) -> bool:
        if self.revert_state.active_setting != CUSTOM_SETTING:
            return False
        return values == self.revert_state.custom_values

    def on_slider_changed(self, _slider: Gtk.Scale) -> None:
        self._update_value_labels()
        if self.is_updating_sliders:
            return
        self._schedule_preview()

    def on_apply(self, _button: Gtk.Button) -> None:
        self._flush_preview()
        values = self._current_values()

        committed_state: SessionState | None = None

        def commit_action() -> None:
            nonlocal committed_state
            committed_state = self.backend.commit(values)

        if not self._run_with_auth_retry(commit_action):
            return

        self.revert_state = committed_state or self.revert_state
        self.last_preview_state = self.revert_state
        self.has_unsaved_preview = False
        self._set_status(t(self.preferences.language, "status_saved"), "#1f7a1f")

    def on_reset(self, _button: Gtk.Button) -> None:
        self._set_slider_values(IconValues())
        self._update_value_labels()
        self._schedule_preview()
        self._set_status(t(self.preferences.language, "status_defaults_selected"), "#cc7a00")

    def on_adjust_slider(self, _button: Gtk.Button, title_key: str, delta: int) -> None:
        self._step_slider(self._slider_for_key(title_key), delta)

    def on_open_page(self, _item: Gtk.Widget, page_index: int) -> None:
        self.pages.set_current_page(page_index)

    def on_reload_desktop_entries(self, *_args) -> None:
        self.reload_desktop_entries(preserve_selection=True)

    def on_reload_layouts(self, *_args) -> None:
        self.reload_layouts(preserve_selection=True)

    def on_desktop_entry_selected(self, selection: Gtk.TreeSelection) -> None:
        model, tree_iter = selection.get_selected()
        if tree_iter is None:
            self._clear_desktop_form()
            self._set_desktop_status(t(self.preferences.language, "desktop_select_hint"), "#666666")
            return

        path = model.get_value(tree_iter, 0)
        entry = self.desktop_store.load_entry(path)
        self._fill_desktop_form(entry)
        self._set_desktop_status(t(self.preferences.language, "desktop_select_hint"), "#666666")

    def on_icon_entry_changed(self, entry: Gtk.Entry) -> None:
        self._update_icon_preview(entry.get_text())

    def on_layout_selected(self, selection: Gtk.TreeSelection) -> None:
        model, tree_iter = selection.get_selected()
        if tree_iter is None:
            self._clear_layout_details()
            self._set_layout_status(t(self.preferences.language, "layouts_hint"), "#666666")
            return

        key = model.get_value(tree_iter, 0)
        record = self.layout_store.get_layout(key)
        if record is None:
            self._clear_layout_details()
            return
        self._fill_layout_details(record)
        self._set_layout_status(t(self.preferences.language, "layouts_hint"), "#666666")

    def on_choose_icon(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title=t(self.preferences.language, "desktop_icon_dialog"),
            transient_for=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "password_continue"), Gtk.ResponseType.OK)
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            selected = dialog.get_filename()
            if selected:
                self.desktop_icon_entry.set_text(selected)
        dialog.destroy()

    def on_clear_icon(self, _button: Gtk.Button) -> None:
        self.desktop_icon_entry.set_text("")

    def on_save_desktop_entry(self, _button: Gtk.Button) -> None:
        if not self.selected_desktop_path:
            self._set_desktop_status(t(self.preferences.language, "desktop_select_hint"), "#cc7a00")
            return

        try:
            saved = self.desktop_store.save_entry(
                original_path=self.selected_desktop_path,
                file_name=self.desktop_file_name_entry.get_text(),
                display_name=self.desktop_display_name_entry.get_text(),
                icon=self.desktop_icon_entry.get_text(),
                exec_command=self.desktop_exec_entry.get_text(),
                comment=self.desktop_comment_entry.get_text(),
            )
        except FileExistsError:
            self._set_desktop_status(t(self.preferences.language, "desktop_conflict"), "red")
            return
        except OSError as exc:
            self._set_desktop_status(str(exc), "red")
            return

        self.selected_desktop_path = saved.path
        self.reload_desktop_entries(preserve_selection=True)
        self._set_desktop_status(t(self.preferences.language, "desktop_saved"), "#1f7a1f")

    def on_save_layout(self, _button: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=t(self.preferences.language, "layouts_save_dialog_title"),
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "password_continue"), Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)
        label = Gtk.Label(label=t(self.preferences.language, "layouts_save_dialog_label"))
        label.set_xalign(0)
        content.pack_start(label, False, False, 0)
        entry = Gtk.Entry()
        entry.set_text(self._default_layout_name())
        entry.set_activates_default(True)
        content.pack_start(entry, False, False, 0)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.show_all()
        response = dialog.run()
        name = entry.get_text().strip()
        dialog.destroy()
        if response != Gtk.ResponseType.OK or not name:
            return

        try:
            snapshot = self.layout_service.capture_current_layout()
            record = self.layout_store.save_layout(name, snapshot.layout)
        except LayoutError as exc:
            message = t(self.preferences.language, "layouts_no_coords") if str(exc) == "NO_COORD" else str(exc)
            self._set_layout_status(message, "red")
            return

        self.selected_layout_key = record.key
        self.reload_layouts(preserve_selection=True)
        self._set_layout_status(t(self.preferences.language, "layouts_saved"), "#1f7a1f")

    def on_toggle_autoload_layout(self, _button: Gtk.Button) -> None:
        record = self.layout_store.get_layout(self.selected_layout_key or "")
        if record is None:
            self._set_layout_status(t(self.preferences.language, "layouts_no_selection"), "#cc7a00")
            return

        if self.preferences.startup_layout_key == record.key:
            self.preferences.startup_layout_key = None
            self.autostart.disable()
            self.watcher_autostart.disable()
            self._save_preferences()
            self.layouts_autoload_btn.set_label(self._autoload_button_label())
            self.layouts_startup_label.set_text(self._startup_summary_text())
            self._set_layout_status(t(self.preferences.language, "layouts_autoload_disabled"), "#cc7a00")
            return

        self.preferences.startup_layout_key = record.key
        self.autostart.enable()
        self.watcher_autostart.enable()
        self._save_preferences()
        self.layouts_autoload_btn.set_label(self._autoload_button_label())
        self.layouts_startup_label.set_text(self._startup_summary_text())
        self._set_layout_status(t(self.preferences.language, "layouts_autoload_enabled"), "#1f7a1f")

    def on_restore_layout(self, _button: Gtk.Button) -> None:
        record = self.layout_store.get_layout(self.selected_layout_key or "")
        if record is None:
            self._set_layout_status(t(self.preferences.language, "layouts_no_selection"), "#cc7a00")
            return

        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=t(self.preferences.language, "layouts_restore_title"),
        )
        dialog.format_secondary_text(t(self.preferences.language, "layouts_restore_message").format(name=record.name))
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return

        try:
            self.layout_service.restore_layout(record.layout)
        except LayoutError as exc:
            self._set_layout_status(str(exc), "red")
            return

        self._set_layout_status(t(self.preferences.language, "layouts_restored"), "#1f7a1f")

    def on_rename_layout(self, _button: Gtk.Button) -> None:
        record = self.layout_store.get_layout(self.selected_layout_key or "")
        if record is None:
            self._set_layout_status(t(self.preferences.language, "layouts_no_selection"), "#cc7a00")
            return

        dialog = Gtk.Dialog(
            title=t(self.preferences.language, "layouts_rename_dialog_title"),
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "password_continue"), Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_spacing(10)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)
        label = Gtk.Label(label=t(self.preferences.language, "layouts_rename_dialog_label"))
        label.set_xalign(0)
        content.pack_start(label, False, False, 0)
        entry = Gtk.Entry()
        entry.set_text(record.name)
        entry.set_activates_default(True)
        content.pack_start(entry, False, False, 0)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.show_all()
        response = dialog.run()
        new_name = entry.get_text().strip()
        dialog.destroy()
        if response != Gtk.ResponseType.OK or not new_name:
            return

        self.layout_store.rename_layout(record.key, new_name)
        self.selected_layout_key = record.key
        self.reload_layouts(preserve_selection=True)
        self._set_layout_status(t(self.preferences.language, "layouts_renamed"), "#1f7a1f")

    def on_delete_layout(self, _button: Gtk.Button) -> None:
        record = self.layout_store.get_layout(self.selected_layout_key or "")
        if record is None:
            self._set_layout_status(t(self.preferences.language, "layouts_no_selection"), "#cc7a00")
            return

        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=t(self.preferences.language, "layouts_delete_title"),
        )
        dialog.format_secondary_text(t(self.preferences.language, "layouts_delete_message").format(name=record.name))
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return

        self.layout_store.delete_layout(record.key)
        if self.preferences.startup_layout_key == record.key:
            self.preferences.startup_layout_key = None
            self.autostart.disable()
            self._save_preferences()
        self.selected_layout_key = None
        self.reload_layouts(preserve_selection=False)
        self._set_layout_status(t(self.preferences.language, "layouts_deleted"), "#1f7a1f")

    def reload_applications_async(self) -> None:
        if self.applications_loading:
            return

        self.applications_loading = True
        self.application_issues = []
        self.application_provider_errors = []
        self._set_applications_status(t(self.preferences.language, "applications_loading"), "#666666")
        # Keep existing list visible; just disable controls while loading
        self._set_application_controls_sensitive(True)

        worker = threading.Thread(target=self._load_applications_worker, daemon=True)
        worker.start()

    def _load_applications_worker(self) -> None:
        try:
            snapshot = self.application_registry.load()
        except Exception as exc:
            snapshot = ApplicationSnapshot(applications=[], provider_errors=[str(exc)])
        GLib.idle_add(self._finish_applications_load, snapshot)

    def _finish_applications_load(self, snapshot: ApplicationSnapshot) -> bool:
        self.applications_loading = False
        self.applications = snapshot.applications
        self.application_issues = snapshot.issues
        self.application_provider_errors = snapshot.provider_errors
        self._render_applications_list()

        if self.application_provider_errors and not self.applications:
            self._set_applications_status(t(self.preferences.language, "applications_load_partial"), "#cc7a00")
        else:
            self._set_applications_status(t(self.preferences.language, "applications_loaded"), "#1f7a1f")

        # On first load, run silent background update cache check
        if not hasattr(self, "_startup_update_done"):
            self._startup_update_done = True
            def _silent_check():
                self.application_registry.refresh_update_cache_silent()
                GLib.idle_add(self.reload_applications_async)
            threading.Thread(target=_silent_check, daemon=True).start()

        return False

    def on_reload_applications(self, *_args) -> None:
        self.reload_applications_async()

    def on_check_for_updates(self, *_args) -> None:
        lang = self.preferences.language
        self._run_application_task(
            self.application_registry.refresh_update_cache,
            "applications_updates_checked",
            refresh_after=True,
            show_progress=True,
            progress_title=t(lang, "applications_progress_check"),
            progress_message="",
        )

    def on_applications_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.application_search_text = entry.get_text()
        self._render_applications_list()

    def on_application_filter_toggled(self, button: Gtk.ToggleButton, source: str) -> None:
        if getattr(self, "_updating_application_filters", False):
            return
        if not button.get_active():
            if source == self.application_filter_source:
                button.set_active(True)
            return

        self._updating_application_filters = True
        for filter_source, filter_button in self.application_filter_buttons.items():
            filter_button.set_active(filter_source == source)
        self._updating_application_filters = False
        self.application_filter_source = source
        self._render_applications_list()

    def on_application_tree_activated(self, _tree: Gtk.TreeView, path, _col) -> None:
        """Double-click launches the application."""
        store = self.applications_store
        it = store.get_iter(path)
        if it is None:
            return
        application = store.get_value(it, _AC_APP)
        if application is not None:
            self.on_launch_application(None, application)

    def on_application_tree_button_press(self, _tree: Gtk.TreeView, event) -> bool:
        if event.button != 3:
            return False
        result = self.applications_tree.get_path_at_pos(int(event.x), int(event.y))
        if result is None:
            return False
        path, _col, _cx, _cy = result
        self.applications_tree.set_cursor(path)
        it = self.applications_store.get_iter(path)
        if it is None:
            return False
        application = self.applications_store.get_value(it, _AC_APP)
        if application is None:
            return False
        self._show_application_context_menu(application, event)
        return True

    def on_application_selection_changed(self, selection: Gtk.TreeSelection) -> None:
        model, it = selection.get_selected()
        has_sel = it is not None
        application = model.get_value(it, _AC_APP) if it is not None else None
        actionable = has_sel and not self.applications_busy and not self.applications_loading
        for btn in (self.applications_launch_btn, self.applications_action_location_btn, self.applications_action_remove_btn):
            btn.set_sensitive(actionable)
        if self.applications_action_update_btn is not None:
            update_ok = (
                actionable
                and application is not None
                and application.update_available
                and (application.source != SOURCE_APPIMAGE or application.update_supported)
            )
            self.applications_action_update_btn.set_sensitive(update_ok)

    def _on_selected_app_action(self, callback) -> None:
        selection = self.applications_tree.get_selection()
        model, it = selection.get_selected()
        if it is None:
            return
        application = model.get_value(it, _AC_APP)
        if application is not None:
            callback(None, application)

    def _show_application_context_menu(self, application: UnifiedApplication, event) -> None:
        menu = Gtk.Menu()
        items = [
            (t(self.preferences.language, "applications_launch"), self.on_launch_application, not self.applications_busy),
            (
                t(self.preferences.language, "applications_update"),
                self.on_update_application,
                not self.applications_busy and (application.source != SOURCE_APPIMAGE or application.update_supported),
            ),
            (t(self.preferences.language, "applications_open_location"), self.on_open_application_location, not self.applications_busy),
            (t(self.preferences.language, "applications_remove"), self.on_remove_application, not self.applications_busy),
        ]
        for label, callback, sensitive in items:
            item = Gtk.MenuItem(label=label)
            item.set_sensitive(sensitive)
            item.connect("activate", lambda _item, func=callback: func(None, application))
            menu.append(item)

        menu.show_all()
        if hasattr(menu, "popup_at_pointer"):
            menu.popup_at_pointer(event)
        else:
            menu.popup(None, None, None, None, event.button, event.time)

    def on_launch_application(self, _button: Gtk.Button | None, application: UnifiedApplication) -> None:
        self._run_application_task(
            lambda: self.application_registry.launch(application),
            "applications_launch_started",
            refresh_after=False,
        )

    def on_update_application(self, _button: Gtk.Button | None, application: UnifiedApplication) -> None:
        lang = self.preferences.language
        self._run_application_task(
            lambda: self.application_registry.update(application),
            "applications_update_done",
            refresh_after=True,
            show_progress=True,
            progress_title=t(lang, "applications_progress_update"),
            progress_message=application.name,
        )

    def on_open_application_location(self, _button: Gtk.Button | None, application: UnifiedApplication) -> None:
        self._run_application_task(
            lambda: self.application_registry.open_location(application),
            "applications_location_opened",
            refresh_after=False,
        )

    def on_update_all_applications(self, _button: Gtk.Button) -> None:
        if not self.applications:
            self._set_applications_status(t(self.preferences.language, "applications_empty"), "#cc7a00")
            return
        lang = self.preferences.language
        self._run_application_task(
            lambda: self.application_registry.update_all(self.applications),
            "applications_update_done",
            refresh_after=True,
            show_progress=True,
            progress_title=t(lang, "applications_progress_update_all"),
            progress_message="",
        )

    def on_remove_application(self, _button: Gtk.Button | None, application: UnifiedApplication) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=t(self.preferences.language, "applications_remove_title"),
        )
        dialog.format_secondary_text(
            t(self.preferences.language, "applications_remove_message").format(
                name=application.name,
                source=self._application_source_label(application.source),
            )
        )
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return

        lang = self.preferences.language
        self._run_application_task(
            lambda: self.application_registry.remove(application),
            "applications_remove_done",
            refresh_after=True,
            show_progress=True,
            progress_title=t(lang, "applications_progress_remove"),
            progress_message=application.name,
        )

    def _run_application_task(
        self,
        task: Callable[[], None],
        success_key: str,
        refresh_after: bool,
        retry: bool = False,
        show_progress: bool = False,
        progress_title: str = "",
        progress_message: str = "",
    ) -> None:
        if self.applications_busy and not retry:
            return

        self.applications_busy = True
        self._set_application_controls_sensitive(False)
        self._set_applications_status(t(self.preferences.language, "applications_action_running"), "#666666")

        progress_dialog: OperationProgressWindow | None = None
        if show_progress:
            progress_dialog = OperationProgressWindow(
                title=progress_title, message=progress_message, parent=self
            )
            self.application_registry.runner.set_output_callback(
                lambda line: GLib.idle_add(progress_dialog.append_log, line)
            )

        def worker() -> None:
            try:
                task()
            except AuthRequiredError as exc:
                self.application_registry.runner.set_output_callback(None)
                if progress_dialog is not None:
                    GLib.idle_add(progress_dialog.destroy)
                GLib.idle_add(
                    self._handle_application_auth_required,
                    task, success_key, refresh_after, exc, retry,
                    show_progress, progress_title, progress_message,
                )
            except BackendError as exc:
                self.application_registry.runner.set_output_callback(None)
                msg = self._application_error_message(str(exc))
                if progress_dialog is not None:
                    GLib.idle_add(progress_dialog.finish, False, msg)
                GLib.idle_add(self._finish_application_task, False, msg, False)
            except Exception as exc:
                self.application_registry.runner.set_output_callback(None)
                msg = str(exc)
                if progress_dialog is not None:
                    GLib.idle_add(progress_dialog.finish, False, msg)
                GLib.idle_add(self._finish_application_task, False, msg, False)
            else:
                self.application_registry.runner.set_output_callback(None)
                msg = t(self.preferences.language, success_key)
                if progress_dialog is not None:
                    GLib.idle_add(progress_dialog.finish, True, msg)
                GLib.idle_add(self._finish_application_task, True, msg, refresh_after)

        threading.Thread(target=worker, daemon=True).start()

    def _handle_application_auth_required(
        self,
        task: Callable[[], None],
        success_key: str,
        refresh_after: bool,
        exc: AuthRequiredError,
        retry: bool,
        show_progress: bool = False,
        progress_title: str = "",
        progress_message: str = "",
    ) -> bool:
        password = self._ask_sudo_password(
            retry=retry or exc.password_failed,
            message_key="applications_password_message",
            retry_key="applications_password_retry",
        )
        if password is None:
            self._finish_application_task(False, t(self.preferences.language, "status_cancelled"), False)
            return False

        self.application_registry.set_sudo_password(password)
        self.applications_busy = False
        self._run_application_task(
            task, success_key, refresh_after, retry=True,
            show_progress=show_progress, progress_title=progress_title, progress_message=progress_message,
        )
        return False

    def _finish_application_task(self, success: bool, message: str, refresh_after: bool) -> bool:
        self.applications_busy = False
        self._set_application_controls_sensitive(True)
        self._set_applications_status(message, "#1f7a1f" if success else "red")
        if refresh_after:
            self.reload_applications_async()
        return False

    def on_open_settings(self, _button: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=t(self.preferences.language, "settings_title"),
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "settings_save"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)

        content = dialog.get_content_area()
        content.set_spacing(12)
        content.set_margin_top(14)
        content.set_margin_bottom(14)
        content.set_margin_start(14)
        content.set_margin_end(14)

        subtitle = Gtk.Label(label=t(self.preferences.language, "settings_subtitle"))
        subtitle.set_xalign(0)
        subtitle.set_line_wrap(True)
        content.pack_start(subtitle, False, False, 0)

        form = Gtk.Grid(column_spacing=12, row_spacing=12)
        content.pack_start(form, False, False, 0)

        language_label = Gtk.Label(label=t(self.preferences.language, "language"))
        language_label.set_xalign(0)
        theme_label = Gtk.Label(label=t(self.preferences.language, "theme"))
        theme_label.set_xalign(0)
        scale_label = Gtk.Label(label=t(self.preferences.language, "ui_scale"))
        scale_label.set_xalign(0)

        language_combo = Gtk.ComboBoxText()
        language_combo.append("tr", t(self.preferences.language, "language_tr"))
        language_combo.append("en", t(self.preferences.language, "language_en"))
        language_combo.set_active_id(self.preferences.language)

        theme_combo = Gtk.ComboBoxText()
        theme_combo.append("system", t(self.preferences.language, "theme_system"))
        theme_combo.append("dark", t(self.preferences.language, "theme_dark"))
        theme_combo.append("light", t(self.preferences.language, "theme_light"))
        theme_combo.set_active_id(self.preferences.theme)

        scale_combo = Gtk.ComboBoxText()
        scale_combo.append("90", t(self.preferences.language, "scale_90"))
        scale_combo.append("100", t(self.preferences.language, "scale_100"))
        scale_combo.append("110", t(self.preferences.language, "scale_110"))
        scale_combo.append("125", t(self.preferences.language, "scale_125"))
        scale_combo.set_active_id(getattr(self.preferences, "scale", "100"))

        form.attach(language_label, 0, 0, 1, 1)
        form.attach(language_combo, 1, 0, 1, 1)
        form.attach(theme_label, 0, 1, 1, 1)
        form.attach(theme_combo, 1, 1, 1, 1)
        form.attach(scale_label, 0, 2, 1, 1)
        form.attach(scale_combo, 1, 2, 1, 1)

        dialog.show_all()
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            language = language_combo.get_active_id() or self.preferences.language
            theme = theme_combo.get_active_id() or self.preferences.theme
            scale = scale_combo.get_active_id() or getattr(self.preferences, "scale", "100")
            self.preferences.language = language
            self.preferences.theme = theme
            self.preferences.scale = scale
            self._apply_theme()
            self._save_preferences()
            self._refresh_texts()
            self._set_status(t(self.preferences.language, "settings_saved"), "#1f7a1f")
        dialog.destroy()

    def on_export_applications_inventory(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title="Envanteri Dışa Aktar (schema: 1)" if self.preferences.language == "tr" else "Export Inventory (schema: 1)",
            parent=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_button(t(self.preferences.language, "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(t(self.preferences.language, "desktop_save"), Gtk.ResponseType.OK)
        dialog.set_current_name("zorin-applications-inventory.json")
        if dialog.run() == Gtk.ResponseType.OK:
            target = dialog.get_filename()
            if target:
                from pathlib import Path as _Path
                from studio.core.atomic_io import atomic_write_text

                auto_names = {
                    e.filename for e in getattr(self.startup_page, "entries", []) if e.enabled
                }
                payload = export_inventory_json(self.applications, autostart_desktop_names=auto_names)
                atomic_write_text(_Path(target), payload, mode=0o644)
                self.history_store.record(
                    category="inventory", action="export", target=target, status="success"
                )
        dialog.destroy()

    def on_open_selected_in_sourcedock(self, _btn: Gtk.Button) -> None:
        app = self._get_selected_application()
        if app is not None:
            open_in_sourcedock_details(app)

    def on_delete_event(self, _widget: Gtk.Widget, _event) -> bool:
        self.desktop_watcher.stop()
        if hasattr(self, "startup_page"):
            self.startup_page.stop_monitor()
        if self.preview_source_id is not None:
            GLib.source_remove(self.preview_source_id)
            self.preview_source_id = None

        if not self.has_unsaved_preview or self.backend is None or self.revert_state is None:
            return False

        if not self._run_with_auth_retry(lambda: self.backend.restore_state(self.revert_state)):
            self._set_status(t(self.preferences.language, "status_restore_failed"), "red")
            return True

        return False
