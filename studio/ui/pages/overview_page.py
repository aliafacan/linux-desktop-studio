"""System summary, attention notices and common destinations."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from i18n import t, translate_status
from studio.core.app_inventory import find_sourcedock_command, open_sourcedock_updates
from studio.system_info.collector import collect_memory_info
from studio.ui.components import information_row, responsive_flowbox, section_title, settings_group
from studio.ui.pages.history_page import history_action_label
from zorin_ui.gtk3 import inline_banner, page_header


class OverviewPageController:
    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.header = page_header()
        self.container.pack_start(self.header, False, False, 0)

        self.attention_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.attention_box.set_no_show_all(True)
        self.container.pack_start(self.attention_box, False, False, 0)

        self.header.subtitle_label.set_no_show_all(True)
        self.summary_title = section_title("")
        self.summary_group = settings_group()
        self._add_section(self.summary_title, self.summary_group)

        self.quick_title = section_title("")
        self.quick_flow = responsive_flowbox(spacing=8, max_per_line=5)
        self._add_section(self.quick_title, self.quick_flow)
        self.quick_actions: dict[str, Gtk.Button] = {}
        for page in ("icon_settings", "extensions", "system_information", "profiles", "startup"):
            button = Gtk.Button()
            button.connect("clicked", lambda _button, key=page: self.window._navigate_to(key))
            self.quick_flow.add(button)
            self.quick_actions[page] = button

        self.recent_title = section_title("")
        self.recent_group = settings_group()
        self._add_section(self.recent_title, self.recent_group)

        self.source_title = section_title("SourceDock")
        self.source_flow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.source_open = Gtk.Button()
        self.source_open.connect("clicked", self._launch_sourcedock)
        self.source_updates = Gtk.Button()
        self.source_updates.connect("clicked", lambda _button: open_sourcedock_updates())
        self.source_flow.pack_start(self.source_open, False, False, 0)
        self.source_flow.pack_start(self.source_updates, False, False, 0)
        self.source_section = self._add_section(self.source_title, self.source_flow)
        self.source_section.set_no_show_all(True)

    def _tr(self, turkish: str, english: str) -> str:
        return turkish if self.window.preferences.language == "tr" else english

    def _add_section(self, title: Gtk.Label, content: Gtk.Widget) -> Gtk.Box:
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        section.pack_start(title, False, False, 0)
        section.pack_start(content, False, False, 0)
        self.container.pack_start(section, False, False, 0)
        return section

    def _launch_sourcedock(self, _button: Gtk.Button) -> None:
        command = find_sourcedock_command()
        if command:
            subprocess.Popen(command, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _refresh_summary(self) -> None:
        unknown = self._tr("Bilinmiyor", "Unknown")
        try:
            os_name = platform.freedesktop_os_release().get("PRETTY_NAME", unknown)
        except OSError:
            os_name = unknown
        try:
            load = f"{os.getloadavg()[0]:.2f}"
        except OSError:
            load = unknown

        ram = unknown
        try:
            memory = collect_memory_info()
            if memory.total_bytes > 0:
                ram = f"{100 * memory.used_bytes / memory.total_bytes:.0f}%"
        except OSError:
            pass

        rows = (
            (self._tr("İşletim sistemi", "Operating system"), os_name),
            (self._tr("Masaüstü", "Desktop"), os.environ.get("XDG_CURRENT_DESKTOP") or unknown),
            (self._tr("Oturum", "Session"), os.environ.get("XDG_SESSION_TYPE") or unknown),
            (self._tr("İşlemci yükü (1 dk)", "CPU load (1 min)"), load),
            (self._tr("Bellek kullanımı", "Memory usage"), ram),
        )
        for child in self.summary_group.get_children():
            child.destroy()
        for title, value in rows:
            self.summary_group.pack_start(information_row(title, value), False, False, 0)
        self.summary_group.show_all()

    def _refresh_attention(self) -> None:
        for child in self.attention_box.get_children():
            child.destroy()
        services = getattr(self.window.services_page, "user_units", ())
        failed = sum(unit.active_state == "failed" or unit.sub_state == "failed" for unit in services)
        extensions = getattr(getattr(self.window, "extensions_page", None), "extensions", ())
        incompatible = any(not extension.compatible for extension in extensions)
        restore = getattr(self.window.profiles_page, "restore_service", None)
        pending = restore is not None and restore.detect_incomplete_restore()
        try:
            disk = shutil.disk_usage(os.path.expanduser("~"))
            disk_full = disk.total > 0 and disk.used / disk.total >= 0.95
        except OSError:
            disk_full = False

        notices = (
            (failed, self._tr(f"{failed} kullanıcı servisi başarısız.", f"{failed} user service(s) failed.")),
            (incompatible, self._tr("Uyumsuz GNOME eklentileri bulundu.", "Incompatible GNOME extensions detected.")),
            (pending, self._tr("Yarım kalan bir profil işlemi bulundu.", "A profile operation was interrupted.")),
            (disk_full, self._tr("Ev dizininin bulunduğu disk dolmak üzere.", "The disk containing your home folder is nearly full.")),
        )
        self.attention_box.set_visible(any(condition for condition, _ in notices))
        for condition, message in notices:
            if condition:
                banner = inline_banner(message, role="warning", language=self.window.preferences.language)
                self.attention_box.pack_start(banner, False, False, 0)
                banner.show_all()

    def refresh(self) -> None:
        language = self.window.preferences.language
        self.header.set_texts(t(language, "nav_overview"))
        self.header.subtitle_label.hide()
        self.summary_title.set_text(self._tr("Sistem özeti", "System summary"))
        self.quick_title.set_text(self._tr("Hızlı erişim", "Quick access"))
        self.recent_title.set_text(self._tr("Son işlemler", "Recent actions"))
        self.source_open.set_label(self._tr("SourceDock’u aç", "Open SourceDock"))
        self.source_updates.set_label(self._tr("Güncellemeler", "Updates"))
        self.source_title.show()
        self.source_flow.show_all()
        self.source_section.set_visible(bool(find_sourcedock_command()))
        self._refresh_summary()
        self._refresh_attention()

        for page, label_key in (
            ("icon_settings", "nav_desktop_layout"),
            ("extensions", "nav_extensions"),
            ("system_information", "nav_system_info"),
            ("profiles", "nav_profiles"),
            ("startup", "tab_startup"),
        ):
            self.quick_actions[page].set_label(t(language, label_key))

        for child in self.recent_group.get_children():
            child.destroy()
        recent = self.window.history_store.load()[:4]
        if recent:
            for item in recent:
                status = translate_status(language, item.status)
                self.recent_group.pack_start(
                    information_row(f"{history_action_label(language, item.action)} · {item.target}", f"{item.timestamp} · {status}"), False, False, 0,
                )
        else:
            self.recent_group.pack_start(
                information_row(self._tr("Henüz kayıtlı işlem yok.", "No recorded actions yet."), ""),
                False, False, 0,
            )
        self.recent_group.show_all()
