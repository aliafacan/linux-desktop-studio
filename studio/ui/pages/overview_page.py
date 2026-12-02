"""Desktop Studio overview using the local, data-first GTK presentation layer."""

from __future__ import annotations

import os
import platform
import shutil
import threading

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from i18n import t, translate_status
from studio.system_info.collector import collect_cpu_info, collect_gpu_info, collect_memory_info
from studio.system_info.presentation import cpu_counters, cpu_utilization, desktop_name, device_model, session_name
from studio.ui.pages.history_page import history_action_label
from studio.ui.presentation import ActionTile, MetricCard, SectionGroup, StatusRow, StudioPageHeader
from zorin_ui.gtk3 import inline_banner, resolve_symbolic_icon


class OverviewPageController:
    def __init__(self, window, container: Gtk.Box) -> None:
        self.window, self.container = window, container
        self._cpu_sample = None
        self._cpu_source = 0
        self._gpu_name = ""
        self._gpu_loaded = False
        self._gpu_probe_started = False
        self._destroyed = False
        actions = Gtk.Button()
        actions.add(Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON))
        actions.set_tooltip_text(self._tr("Yenile", "Refresh"))
        actions.get_accessible().set_name(self._tr("Yenile", "Refresh"))
        actions.connect("clicked", lambda _button: self.refresh())
        self.refresh_button = actions
        self.header = StudioPageHeader(actions=(actions,))
        container.pack_start(self.header, False, False, 0)

        self.attention_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        container.pack_start(self.attention_box, False, False, 0)

        self.identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.identity.get_style_context().add_class("ds-metric-card")
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon("computer-symbolic"), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(28)
        icon.get_style_context().add_class("ds-icon")
        self.identity_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.distribution = Gtk.Label(xalign=0)
        self.distribution.get_style_context().add_class("ds-card-title")
        self.device = Gtk.Label(xalign=0)
        self.device.set_ellipsize(Pango.EllipsizeMode.END)
        self.device.get_style_context().add_class("ds-device-name")
        self.session = Gtk.Label(xalign=0)
        self.session.set_ellipsize(Pango.EllipsizeMode.END)
        self.session.get_style_context().add_class("ds-secondary-text")
        self.identity_text.pack_start(self.distribution, False, False, 0)
        self.identity_text.pack_start(self.device, False, False, 0)
        self.identity_text.pack_start(self.session, False, False, 0)
        self.identity_specs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.cpu_spec = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.memory_spec = Gtk.Label(xalign=0)
        self.gpu_spec = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        for fact in (self.cpu_spec, self.memory_spec, self.gpu_spec):
            fact.get_style_context().add_class("ds-secondary-text")
            self.identity_specs.pack_start(fact, False, False, 0)
        self.gpu_spec.set_no_show_all(True)
        self.gpu_spec.hide()
        self.identity_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        self.identity_content.pack_start(self.identity_text, True, True, 0)
        self.identity_content.pack_start(self.identity_specs, True, True, 0)
        self.identity.pack_start(icon, False, False, 0)
        self.identity.pack_start(self.identity_content, True, True, 0)
        self.identity.connect("size-allocate", self._on_identity_width)
        container.pack_start(self.identity, False, False, 0)

        self.metrics = {
            "cpu": MetricCard("", "cpu-symbolic", detail=""),
            "memory": MetricCard("", "memory-symbolic", detail=""),
            "storage": MetricCard("", "drive-harddisk-symbolic", detail=""),
        }
        self.metrics_flow = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=12)
        self._resource_columns = 1
        self._resource_layout_pending = False
        self.metrics_flow.connect("size-allocate", self._on_resource_width)
        for row, card in enumerate(self.metrics.values()):
            card.set_hexpand(True)
            card.set_valign(Gtk.Align.FILL)
            self.metrics_flow.attach(card, 0, row, 1, 1)
        # Compatibility views for callers that used the earlier summary widgets.
        self.summary_group = self.metrics_flow
        self._metrics = {key: (card.title_label, card.value_label) for key, card in self.metrics.items()}
        self.resources = SectionGroup()
        self.resources.pack_start(self.metrics_flow, False, False, 0)
        container.pack_start(self.resources, False, False, 0)
        self._add_heading(self.resources, self._tr("Kaynak kullanımı", "Resource usage"))

        self.disk_group = SectionGroup()
        disk_heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.disk_heading_label = Gtk.Label(label=self._tr("Disk sağlığı", "Disk health"), xalign=0)
        self.disk_heading_label.get_style_context().add_class("ds-section-title")
        disk_heading.pack_start(self.disk_heading_label, True, True, 0)
        self.disk_action = Gtk.Button(label=self._tr("Tüm diskler", "All disks") + " →")
        self.disk_action.get_style_context().add_class("ds-section-link")
        self.disk_action.connect("clicked", lambda _button: self.window._navigate_to("disk_health"))
        disk_heading.pack_end(self.disk_action, False, False, 0)
        self.disk_group.pack_start(disk_heading, False, False, 0)
        self.disk_rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.disk_rows.get_style_context().add_class("ds-drive-list")
        self.disk_rows.connect("row-activated", self._on_disk_activated)
        self.disk_group.pack_start(self.disk_rows, False, False, 0)
        container.pack_start(self.disk_group, False, False, 0)

        self.quick = SectionGroup()
        self.quick_flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=12,
                                      row_spacing=12, max_children_per_line=2)
        self.quick_flow.connect("size-allocate", self._on_quick_width)
        self.quick.pack_start(self.quick_flow, False, False, 0)
        container.pack_start(self.quick, False, False, 0)
        self._add_heading(self.quick, self._tr("Hızlı erişim", "Quick access"))
        self.quick_actions = {}
        self._quick_copy = {
            "desktop_settings": ("Masaüstü ayarları", "Desktop settings", "Görünüm ve davranış", "Appearance and behavior"),
            "extensions": ("GNOME eklentileri", "GNOME Extensions", "Kurulu eklentileri yönet", "Manage installed extensions"),
            "applications": ("SourceDock", "SourceDock", "Uygulamaları ve güncellemeleri aç", "Open applications and updates"),
            "profiles": ("Profiller", "Profiles", "Ayarları kaydet ve geri yükle", "Save and restore settings"),
        }
        for key, icon in (("desktop_settings", "preferences-desktop"),
                          ("extensions", "application-x-addon-symbolic"),
                          ("applications", "system-software-install-symbolic"),
                          ("profiles", "user-bookmarks-symbolic")):
            tr_title, en_title, tr_detail, en_detail = self._quick_copy[key]
            tile = ActionTile(self._tr(tr_title, en_title), self._tr(tr_detail, en_detail), icon,
                              (lambda k=key: self.window._navigate_to(k)) if key != "applications" else self._launch_sourcedock)
            tile.set_size_request(180, -1)
            self.quick_flow.add(tile)
            self.quick_actions[key] = tile
        # Keep the historical quick-action lookup available to integrations
        # without adding another tile to the redesigned dashboard.
        legacy_startup_action = Gtk.Button()
        legacy_startup_action.connect("clicked", lambda _button: self.window._navigate_to("startup"))
        self.quick_actions["startup"] = legacy_startup_action

        self.recent_title = Gtk.Label(xalign=0)
        self.recent_title.get_style_context().add_class("ds-section-title")
        container.pack_start(self.recent_title, False, False, 0)
        self.recent_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        container.pack_start(self.recent_rows, False, False, 0)
        self.source_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.source_open = Gtk.Button(label="SourceDock")
        self.source_open.connect("clicked", self._launch_sourcedock)
        self.source_updates = Gtk.Button(label="")
        self.source_updates.connect("clicked", lambda _button: self.window.request_sourcedock("updates"))
        self.source_buttons.pack_start(self.source_open, False, False, 0)
        self.source_buttons.pack_start(self.source_updates, False, False, 0)
        container.pack_start(self.source_buttons, False, False, 0)
        container.connect("destroy", self._stop_sampling)

    def _add_heading(self, group: SectionGroup, title: str) -> None:
        group.title_label = Gtk.Label(label=title, xalign=0)
        group.title_label.get_style_context().add_class("ds-section-title")
        group.pack_start(group.title_label, False, False, 0)
        group.reorder_child(group.title_label, 0)

    def _on_identity_width(self, _widget, allocation) -> None:
        orientation = Gtk.Orientation.VERTICAL if allocation.width < 500 else Gtk.Orientation.HORIZONTAL
        if self.identity_content.get_orientation() != orientation:
            self.identity_content.set_orientation(orientation)

    def _on_resource_width(self, _grid, allocation) -> None:
        columns = 3 if allocation.width >= 720 else 1
        if columns != self._resource_columns and not self._resource_layout_pending:
            self._resource_layout_pending = True
            GLib.idle_add(self._layout_resources, columns)

    def _layout_resources(self, columns: int) -> bool:
        self._resource_layout_pending = False
        if columns == self._resource_columns:
            return GLib.SOURCE_REMOVE
        cards = list(self.metrics.values())
        for card in cards:
            self.metrics_flow.remove(card)
        for index, card in enumerate(cards):
            self.metrics_flow.attach(card, index % columns, index // columns, 1, 1)
        self._resource_columns = columns
        self.metrics_flow.show_all()
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _on_quick_width(flow, allocation) -> None:
        if allocation.width >= 1000:
            maximum = 4
        elif allocation.width >= 700:
            maximum = 2
        else:
            maximum = 1
        if flow.get_max_children_per_line() != maximum:
            flow.set_max_children_per_line(maximum)

    def _tr(self, turkish: str, english: str) -> str:
        return turkish if self.window.preferences.language == "tr" else english

    def _launch_sourcedock(self, _button=None) -> None:
        self.window.request_sourcedock("open")

    @staticmethod
    def _mountpoint(path: str) -> str:
        current = os.path.realpath(path)
        while not os.path.ismount(current):
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
        return current

    def _bytes(self, value: int) -> str:
        for size, unit in ((1024**4, "TiB"), (1024**3, "GiB"), (1024**2, "MiB")):
            if value >= size:
                number = f"{value / size:.1f}"
                return f"{number.replace('.', ',') if self.window.preferences.language == 'tr' else number} {unit}"
        return f"{value} B"

    def _probe_gpu(self) -> None:
        try:
            gpus = collect_gpu_info()
            model = gpus[0].name if gpus else ""
        except Exception:
            model = ""
        GLib.idle_add(self._on_gpu_loaded, model)

    def _on_gpu_loaded(self, model: str) -> bool:
        if self._destroyed:
            return GLib.SOURCE_REMOVE
        self._gpu_name = model
        self._gpu_loaded = True
        self._refresh_identity_specs()
        return GLib.SOURCE_REMOVE

    def _refresh_identity_specs(self) -> None:
        if self._gpu_name:
            self.gpu_spec.set_text(f"GPU: {self._gpu_name}")
            self.gpu_spec.set_tooltip_text(self._gpu_name)
            self.gpu_spec.show()
        else:
            self.gpu_spec.hide()

    def _finish_cpu_sample(self, start) -> bool:
        self._cpu_source = 0
        self._cpu_sample = cpu_utilization(start, cpu_counters())
        self._refresh_summary()
        return GLib.SOURCE_REMOVE

    def _refresh_summary(self) -> None:
        unknown = self._tr("Bilinmiyor", "Unknown")
        try:
            os_name = platform.freedesktop_os_release().get("PRETTY_NAME", unknown)
        except OSError:
            os_name = unknown
        model = device_model()
        self.distribution.set_text(os_name)
        self.device.set_text(model or unknown)
        desktop = desktop_name(os.environ.get("XDG_CURRENT_DESKTOP", "")) or unknown
        session = session_name(os.environ.get("XDG_SESSION_TYPE", "")) or unknown
        self.session.set_text(f"{desktop} · {self._tr('Masaüstü oturumu', 'Session')}: {session}")
        try:
            processor = collect_cpu_info()
            cpu_model = processor.model if processor.model != "Unknown CPU" else ""
            cpu_fallback = self._tr(f"{processor.physical_cores} çekirdek · {processor.logical_cores} iş parçacığı",
                                    f"{processor.physical_cores} cores · {processor.logical_cores} threads")
            cpu_detail = cpu_model or cpu_fallback
        except OSError:
            cpu_detail = self._tr("İşlemci bilgisi alınamadı", "CPU information unavailable")
        self.cpu_spec.set_text(f"CPU: {cpu_detail}")
        self.cpu_spec.set_tooltip_text(cpu_detail)
        self._refresh_identity_specs()

        if self._cpu_sample is None:
            cpu_value, cpu_fraction = "—", None
        else:
            cpu_fraction = self._cpu_sample
            cpu_value = self._tr(f"%{round(cpu_fraction*100)}", f"{round(cpu_fraction*100)}%")
        self.metrics["cpu"].title_label.set_text(self._tr("İşlemci", "CPU"))
        self.metrics["cpu"].update(cpu_value, cpu_detail, cpu_fraction)
        try:
            ram = collect_memory_info()
            fraction = ram.used_bytes / ram.total_bytes if ram.total_bytes else None
            value = self._tr(f"%{round(fraction*100)}", f"{round(fraction*100)}%") if fraction is not None else unknown
            detail = f"{self._bytes(ram.used_bytes)} / {self._bytes(ram.total_bytes)} {self._tr('kullanılıyor', 'used')}" if fraction is not None else self._tr("Bellek ölçülemedi", "Memory unavailable")
            self.memory_spec.set_text(f"RAM: {self._bytes(ram.total_bytes)}" if ram.total_bytes else f"RAM: {unknown}")
        except OSError:
            fraction, value, detail = None, unknown, self._tr("Bellek bilgisi alınamadı", "Memory data unavailable")
            self.memory_spec.set_text(f"RAM: {unknown}")
        self.metrics["memory"].title_label.set_text(self._tr("Bellek", "Memory"))
        self.metrics["memory"].update(value, detail, fraction)
        try:
            mountpoint = self._mountpoint(os.path.expanduser("~"))
            disk = shutil.disk_usage(mountpoint)
            fraction = disk.used / disk.total if disk.total else None
            value = self._tr(f"%{round(fraction*100)}", f"{round(fraction*100)}%") if fraction is not None else unknown
            detail = f"{self._bytes(disk.used)} / {self._bytes(disk.total)} · {mountpoint} {self._tr('dosya sistemi', 'filesystem')}"
        except OSError:
            fraction, value, detail = None, unknown, self._tr("Depolama bilgisi alınamadı", "Storage data unavailable")
        self.metrics["storage"].title_label.set_text(self._tr("Depolama", "Storage"))
        self.metrics["storage"].update(value, detail, fraction)
        self.refresh_disk_health()

    def _stop_sampling(self, _widget: Gtk.Widget) -> None:
        self._destroyed = True
        if self._cpu_source:
            GLib.source_remove(self._cpu_source)
            self._cpu_source = 0

    def _refresh_attention(self) -> None:
        for child in self.attention_box.get_children():
            child.destroy()
        services = getattr(getattr(self.window, "services_page", None), "user_units", ())
        failed = sum(u.active_state == "failed" or u.sub_state == "failed" for u in services)
        extensions = getattr(getattr(self.window, "extensions_page", None), "extensions", ())
        incompatible = any(not e.compatible for e in extensions)
        restore = getattr(getattr(self.window, "profiles_page", None), "restore_service", None)
        pending = restore is not None and restore.detect_incomplete_restore()
        try:
            disk = shutil.disk_usage(os.path.expanduser("~"))
            disk_full = disk.total > 0 and disk.used / disk.total >= .95
        except OSError:
            disk_full = False
        notices = [(bool(failed), self._tr(f"{failed} kullanıcı servisi başarısız.", f"{failed} user service(s) failed.")),
                   (incompatible, self._tr("Uyumsuz GNOME eklentileri bulundu.", "Incompatible GNOME extensions detected.")),
                   (pending, self._tr("Yarım kalan profil işlemi bulundu.", "An incomplete profile operation was found.")),
                   (disk_full, self._tr("Ev dizininin bulunduğu disk dolmak üzere.", "The home volume is nearly full."))]
        for active, message in notices:
            if active:
                self.attention_box.pack_start(inline_banner(message, role="warning", language=self.window.preferences.language), False, False, 0)
        if not any(flag for flag, _ in notices):
            self.attention_box.hide()
            return
        self.attention_box.show_all()

    def refresh_disk_health(self) -> None:
        for child in self.disk_rows.get_children():
            child.destroy()
        controller = getattr(self.window, "disk_health_page", None)
        if controller is None or not getattr(controller, "_inventoried", False):
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label=self._tr("Diskler yükleniyor…", "Loading drives…"), xalign=0))
            self.disk_rows.add(row)
            self.disk_rows.show_all()
            return
        devices = controller.devices
        measured = sum(d.identity in controller.snapshots and controller.snapshots[d.identity].status.value in {"healthy", "attention", "critical"} for d in devices)
        for device in devices[:4]:
            snapshot = controller.snapshots.get(device.identity)
            status, role = controller._state(snapshot) if snapshot else (self._tr("Ölçülmedi", "Not measured"), "neutral")
            detail = f"{controller._format(device.size_bytes, 'bytes')} · {controller._drive_kind(device)}"
            row = Gtk.ListBoxRow()
            row.device_identity = device.identity
            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            icon = Gtk.Image.new_from_icon_name("drive-harddisk-symbolic", Gtk.IconSize.DIALOG)
            icon.set_pixel_size(24)
            icon.get_style_context().add_class("ds-icon")
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            name = Gtk.Label(label=device.model or device.name, xalign=0, ellipsize=3)
            name.get_style_context().add_class("ds-card-title")
            labels.pack_start(name, False, False, 0)
            labels.pack_start(Gtk.Label(label=detail, xalign=0), False, False, 0)
            content.pack_start(icon, False, False, 0)
            content.pack_start(labels, True, True, 0)
            status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            state = Gtk.Label(label=status, xalign=1)
            if role in {"success", "warning", "error"}:
                state.get_style_context().add_class("ds-status-danger" if role == "error" else f"ds-status-{role}")
            status_box.pack_start(state, False, False, 0)
            if snapshot and snapshot.temperature_c is not None:
                status_box.pack_start(Gtk.Label(label=f"{snapshot.temperature_c:.0f} °C", xalign=1), False, False, 0)
            content.pack_end(Gtk.Image.new_from_icon_name("go-next-symbolic", Gtk.IconSize.MENU), False, False, 0)
            content.pack_end(status_box, False, False, 0)
            row.add(content)
            row.get_accessible().set_name(f"{device.model or device.name}, {detail}, {status}")
            self.disk_rows.add(row)
        if not devices:
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label=self._tr("Fiziksel disk bulunamadı", "No physical drives found"), xalign=0))
            self.disk_rows.add(row)
        self.disk_action.set_label(self._tr(f"Tüm diskler · {measured}/{len(devices)} ölçüldü",
                                            f"All disks · {measured}/{len(devices)} measured") + " →")
        self.disk_rows.show_all()

    def _on_disk_activated(self, _list: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        identity = getattr(row, "device_identity", None)
        self.window._navigate_to("disk_health")
        if identity:
            controller = getattr(self.window, "disk_health_page", None)
            if controller is not None:
                controller._choose_drive(None, identity)

    def refresh(self) -> None:
        language = self.window.preferences.language
        if getattr(self.window, "_current_page_key", None) == "overview" and not self._gpu_probe_started:
            self._gpu_probe_started = True
            threading.Thread(target=self._probe_gpu, daemon=True).start()
        self.refresh_button.set_tooltip_text(self._tr("Yenile", "Refresh"))
        self.refresh_button.get_accessible().set_name(self._tr("Yenile", "Refresh"))
        self.header.set_texts(t(language, "nav_overview"), self._tr("Masaüstü ortamınızın, kaynak kullanımının ve disk sağlığının özeti.",
                                                                   "A snapshot of your desktop, resource usage and drive health."))
        self.disk_heading_label.set_text(self._tr("Disk sağlığı", "Disk health"))
        for key, copy in self._quick_copy.items():
            self.quick_actions[key].set_texts(self._tr(copy[0], copy[1]), self._tr(copy[2], copy[3]))
        self.recent_title.set_text(self._tr("Son işlemler", "Recent activity"))
        self.source_open.set_label(self._tr("SourceDock’u aç", "Open SourceDock"))
        self.source_updates.set_label(self._tr("Güncellemeler", "Updates"))
        self._refresh_summary()
        self._refresh_attention()
        for child in self.recent_rows.get_children():
            child.destroy()
        for item in self.window.history_store.load()[:4]:
            status = translate_status(language, item.status)
            self.recent_rows.pack_start(StatusRow(f"{history_action_label(language, item.action)} · {item.target}",
                                                   f"{item.timestamp} · {status}", "info"), False, False, 0)
        self.recent_title.set_visible(bool(self.recent_rows.get_children()))
        self.recent_rows.show_all()
        if not self._cpu_source:
            before = cpu_counters()
            if before is not None:
                self._cpu_source = GLib.timeout_add(400, self._finish_cpu_sample, before)
