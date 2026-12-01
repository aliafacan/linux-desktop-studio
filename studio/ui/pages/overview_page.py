"""System summary, attention notices and common destinations."""

from __future__ import annotations

import os
import platform
import shutil

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from i18n import t, translate_status
from studio.system_info.collector import collect_memory_info
from studio.system_info.presentation import cpu_counters, cpu_utilization, desktop_name, device_model, session_name
from studio.ui.components import information_row, section_title, settings_group
from studio.ui.pages.history_page import history_action_label
from zorin_ui.gtk3 import inline_banner, page_header, resolve_symbolic_icon


class OverviewPageController:
    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.header = page_header()
        self.container.pack_start(self.header, False, False, 0)

        self.attention_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.attention_box.set_no_show_all(True)
        self.container.pack_start(self.attention_box, False, False, 0)

        self.identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.identity.get_style_context().add_class("kit-card")
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon("computer-symbolic"), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(40)
        self.identity.pack_start(icon, False, False, 0)
        identity_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.distribution = section_title("")
        self.device = Gtk.Label(xalign=0, wrap=True)
        self.session = Gtk.Label(xalign=0, wrap=True)
        for label in (self.distribution, self.device, self.session):
            identity_text.pack_start(label, False, False, 0)
        self.session.get_style_context().add_class("dim-label")
        self.identity.pack_start(identity_text, True, True, 0)
        self.container.pack_start(self.identity, False, False, 0)

        self.summary_title = section_title("")
        self.summary_group = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                         column_spacing=10, row_spacing=10, max_children_per_line=3)
        self._add_section(self.summary_title, self.summary_group)
        self._metrics = {}
        for key in ("cpu", "memory", "storage"):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.set_size_request(142, -1)
            card.get_style_context().add_class("kit-card")
            title = Gtk.Label(xalign=0)
            title.get_style_context().add_class("dim-label")
            value = section_title("")
            progress = Gtk.ProgressBar()
            card.pack_start(title, False, False, 0)
            card.pack_start(value, False, False, 0)
            card.pack_start(progress, False, False, 0)
            self.summary_group.add(card)
            self._metrics[key] = title, value, progress
        self._cpu_sample = None
        self._cpu_source = 0
        self.container.connect("destroy", self._stop_sampling)
        self.attention_status = Gtk.Label(xalign=0, wrap=True)
        self.attention_status.get_style_context().add_class("dim-label")
        self.attention_status.set_no_show_all(True)
        self.container.pack_start(self.attention_status, False, False, 0)

        self.disk_summary = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.disk_summary.set_no_show_all(True)
        self.disk_summary_text = Gtk.Label(xalign=0, wrap=True)
        self.disk_summary_text.get_style_context().add_class("dim-label")
        self.disk_summary_button = Gtk.Button()
        self.disk_summary_button.set_valign(Gtk.Align.CENTER)
        self.disk_summary_button.connect("clicked", lambda _button: self.window._navigate_to("disk_health"))
        self.disk_summary.pack_start(self.disk_summary_button, False, False, 0)
        self.disk_summary.pack_start(self.disk_summary_text, True, True, 0)
        self.container.pack_start(self.disk_summary, False, False, 0)

        self.quick_title = section_title("")
        self.quick_flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8,
                                      row_spacing=8, max_children_per_line=5)
        self.quick_flow.set_halign(Gtk.Align.FILL)
        self._add_section(self.quick_title, self.quick_flow)
        self.quick_actions: dict[str, Gtk.Button] = {}
        quick_icons = {
            "icon_settings": "view-paged-symbolic", "extensions": "application-x-addon-symbolic",
            "system_information": "computer-symbolic", "profiles": "user-bookmarks-symbolic",
            "startup": "system-run-symbolic",
        }
        for page, icon_name in quick_icons.items():
            button = Gtk.Button(always_show_image=True)
            button.set_halign(Gtk.Align.START)
            button.set_image(Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.MENU))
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
        self.source_updates.connect("clicked", lambda _button: self.window.request_sourcedock("updates"))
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
        self.window.request_sourcedock("open")

    def _set_metric(self, key: str, fraction: float | None) -> None:
        _, value, progress = self._metrics[key]
        if fraction is None:
            value.set_text("—")
            progress.set_fraction(0)
            progress.get_accessible().set_description(self._tr("Ölçüm yok", "No measurement"))
        else:
            fraction = max(0.0, min(1.0, fraction))
            percentage = round(fraction * 100)
            value.set_text(self._tr(f"%{percentage}", f"{percentage}%"))
            progress.set_fraction(fraction)
            progress.get_accessible().set_description(value.get_text())

    def _stop_sampling(self, _widget: Gtk.Widget) -> None:
        if self._cpu_source:
            GLib.source_remove(self._cpu_source)
            self._cpu_source = 0

    def _finish_cpu_sample(self, start: tuple[int, int]) -> bool:
        self._cpu_source = 0
        self._cpu_sample = cpu_utilization(start, cpu_counters())
        self._set_metric("cpu", self._cpu_sample)
        return GLib.SOURCE_REMOVE

    def _refresh_summary(self) -> None:
        unknown = self._tr("Bilinmiyor", "Unknown")
        try:
            os_name = platform.freedesktop_os_release().get("PRETTY_NAME", unknown)
        except OSError:
            os_name = unknown
        self.distribution.set_text(os_name)
        model = device_model()
        self.device.set_text(model)
        self.device.set_no_show_all(not model)
        self.device.set_visible(bool(model))
        desktop = desktop_name(os.environ.get("XDG_CURRENT_DESKTOP", "")) or unknown
        session = session_name(os.environ.get("XDG_SESSION_TYPE", "")) or unknown
        self.session.set_text(self._tr(f"{desktop} · {session} oturumu", f"{desktop} · {session} session"))
        for key, title in (
            ("cpu", self._tr("İşlemci", "CPU")),
            ("memory", self._tr("Bellek", "Memory")),
            ("storage", self._tr("Depolama", "Storage")),
        ):
            self._metrics[key][0].set_text(title)
            self._metrics[key][2].get_accessible().set_name(title)

        memory = storage = None
        try:
            ram = collect_memory_info()
            memory = ram.used_bytes / ram.total_bytes if ram.total_bytes else None
        except OSError:
            pass
        try:
            disk = shutil.disk_usage(os.path.expanduser("~"))
            storage = disk.used / disk.total if disk.total else None
        except OSError:
            pass
        self._set_metric("cpu", self._cpu_sample)
        self._set_metric("memory", memory)
        self._set_metric("storage", storage)
        if not self._cpu_source:
            start = cpu_counters()
            if start is not None:
                self._cpu_source = GLib.timeout_add(400, self._finish_cpu_sample, start)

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
        has_alert = any(condition for condition, _ in notices)
        self.attention_box.set_visible(has_alert)
        self.attention_status.set_visible(not has_alert)
        self.attention_status.set_text(self._tr("Acil bir sorun algılanmadı.", "No urgent issues detected."))
        for condition, message in notices:
            if condition:
                banner = inline_banner(message, role="warning", language=self.window.preferences.language)
                self.attention_box.pack_start(banner, False, False, 0)
                banner.show_all()

    def refresh_disk_health(self) -> None:
        controller = getattr(self.window, "disk_health_page", None)
        if controller is None:
            return
        self.disk_summary_button.set_label(t(self.window.preferences.language, "disk_health_title"))
        self.disk_summary_text.set_text(controller.summary_text())
        self.disk_summary_button.show()
        self.disk_summary_text.show()
        self.disk_summary.show()

    def refresh(self) -> None:
        language = self.window.preferences.language
        self.header.set_texts(
            t(language, "nav_overview"),
            self._tr(
                "Masaüstü ortamınız, uygulamalarınız, servisleriniz ve profilleriniz için hızlı genel bakış.",
                "Quick overview of your desktop environment, apps, services, and profiles.",
            ),
        )
        self.summary_title.set_text(self._tr("Kaynak kullanımı", "Resource usage"))
        self.quick_title.set_text(self._tr("Hızlı erişim", "Quick access"))
        self.recent_title.set_text(self._tr("Son işlemler", "Recent actions"))
        self.source_open.set_label(self._tr("SourceDock’u aç", "Open SourceDock"))
        self.source_updates.set_label(self._tr("Güncellemeler", "Updates"))
        self.source_title.show()
        self.source_flow.show_all()
        self.source_section.show()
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
