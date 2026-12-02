"""GTK3 drive health, measurement history and confirmed self-tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from i18n import t
from preferences import DISK_HEALTH_INTERVALS
from studio.core.atomic_io import atomic_write_text
from studio.storage_health.deep_diagnostics import (
    DeepDiagnosticReport,
    run_deep_diagnostic,
    supported_diagnostic_options,
)
from studio.storage_health.exporter import export
from studio.storage_health.history import HealthHistory
from studio.storage_health.models import HealthSnapshot, PhysicalDevice
from studio.storage_health.service import StorageHealthService
from studio.storage_health.smartctl import ATA_METRICS
from studio.ui.components import compact_button, compact_toolbar, detail_panel, information_row, section_title, setting_row, settings_group, status_badge
from studio.ui.presentation import HistoryChart, MetricCard, SelectableDriveCard, StatusRow, StudioPageHeader, UsageRing
from zorin_ui.gtk3 import inline_banner

_LOG = logging.getLogger(__name__)
_BLOCK_NAME = re.compile(r"(?:sd[a-z]+|nvme\d+(?:n\d+)?|mmcblk\d+|vd[a-z]+|hd[a-z]+)")
_STATES = {
    "healthy": ("Sağlıklı", "Healthy", "success"),
    "attention": ("Dikkat gerekli", "Attention needed", "warning"),
    "critical": ("Kritik", "Critical", "error"),
    "unknown": ("Bilinmiyor", "Unknown", "neutral"),
    "unsupported": ("Desteklenmiyor", "Unsupported", "neutral"),
    "permission_required": ("Yetki gerekli", "Permission required", "warning"),
}
_METRICS = {
    "temperature_c": ("Sıcaklık", "Temperature", "temperature"),
    "percentage_used": ("Tüketilen dayanıklılık", "Percentage used", "percent"),
    "available_spare": ("Kullanılabilir yedek kapasitesi", "Available spare", "percent"),
    "available_spare_threshold": ("Yedek kapasite eşiği", "Spare threshold", "percent"),
    "data_read_bytes": ("Toplam okunan veri", "Total host reads", "bytes"),
    "data_written_bytes": ("Toplam yazılan veri", "Total host writes", "bytes"),
    "power_on_hours": ("Çalışma süresi", "Power-on hours", "hours"),
    "power_cycles": ("Açılma sayısı", "Power cycles", "count"),
    "unsafe_shutdowns": ("Güvensiz kapanmalar", "Unsafe shutdowns", "count"),
    "media_errors": ("Medya hataları", "Media and data integrity errors", "count"),
    "pending_sectors": ("Bekleyen sektörler", "Pending sectors", "count"),
    "reallocated_sectors": ("Yeniden eşlenen sektörler", "Reallocated sectors", "count"),
    "offline_uncorrectable": ("Düzeltilemeyen sektörler", "Offline uncorrectable sectors", "count"),
    "reported_uncorrectable": ("Bildirilen düzeltilemeyen hatalar", "Reported uncorrectable errors", "count"),
    "crc_errors": ("Bağlantı CRC hataları", "Interface CRC errors", "count"),
    "host_read_commands": ("Okuma komutları", "Host read commands", "count"),
    "host_write_commands": ("Yazma komutları", "Host write commands", "count"),
    "controller_busy_time": ("Denetleyici meşgul süresi", "Controller busy time", "minutes"),
    "error_log_entries": ("Hata günlüğü girdileri", "Error log entries", "count"),
    "warning_temperature_time": ("Uyarı sıcaklığında geçen süre", "Warning temperature time", "minutes"),
    "critical_temperature_time": ("Kritik sıcaklıkta geçen süre", "Critical temperature time", "minutes"),
}
for _sensor in range(1, 9):
    _METRICS[f"temperature_sensor_{_sensor}"] = (f"Sıcaklık sensörü {_sensor}", f"Temperature sensor {_sensor}", "temperature")
for _threshold in (1, 2):
    _METRICS[f"thermal_transition_{_threshold}"] = (
        f"Isıl yönetim geçişleri (eşik {_threshold})", f"Thermal management transitions (threshold {_threshold})", "count",
    )
    _METRICS[f"thermal_time_{_threshold}"] = (
        f"Isıl yönetim süresi (eşik {_threshold})", f"Thermal management time (threshold {_threshold})", "seconds",
    )

_HISTORY_METRICS = (
    "temperature_c", "percentage_used", "available_spare", "data_written_bytes", "data_read_bytes",
    "media_errors", "pending_sectors", "reallocated_sectors", "unsafe_shutdowns",
)
_WARNINGS = {
    "bad_sectors": ("Diskte bozuk sektörler bildirildi.", "The drive reports bad sectors."),
    "smart_threshold": ("Bir SMART özniteliği üretici eşiğinin altında.", "A SMART attribute is below its manufacturer threshold."),
    "nvme_critical_warning": ("NVMe kritik uyarı kaydı etkin.", "The NVMe critical warning register is active."),
    "nvme_reserved_warning": ("NVMe aygıtı tanınmayan bir uyarı biti bildirdi.", "The NVMe device reported an unrecognized warning bit."),
    "smart_failed": ("Diskin SMART genel sağlık testi başarısız oldu.", "The drive failed its overall SMART health check."),
    "nvme_spare": ("Kullanılabilir yedek kapasitesi üretici eşiğinin altında.", "Available spare is below the manufacturer threshold."),
    "nvme_temperature": ("Aygıt sıcaklık eşiğiyle ilgili kritik uyarı verdi.", "The device reported a critical temperature threshold warning."),
    "nvme_reliability": ("NVMe denetleyicisi güvenilirliğin azaldığını bildirdi.", "The NVMe controller reported degraded reliability."),
    "nvme_read_only": ("NVMe ortamı salt okunur duruma geçti.", "The NVMe media entered read-only mode."),
    "nvme_volatile_backup": ("Geçici bellek yedeği başarısız oldu.", "The volatile memory backup failed."),
    "nvme_persistent_region": ("Kalıcı bellek bölgesi güvenilirliğini kaybetti.", "The persistent memory region lost reliability."),
    "media_errors": ("Diskin medya ve veri bütünlüğü sayacı sıfırın üzerinde.", "The drive has recorded media or data integrity errors."),
    "pending_sectors": ("Disk okunması bekleyen sektörler bildirdi.", "The drive reports pending sectors."),
    "reallocated_sectors": ("Disk yeniden eşlenmiş sektörler bildirdi.", "The drive reports reallocated sectors."),
    "offline_uncorrectable": ("Disk çevrimdışı taramada düzeltilemeyen sektörler bildirdi.", "The drive reports offline uncorrectable sectors."),
    "endurance_used": ("Üreticinin dayanıklılık tahmini tükenmiş durumda.", "The manufacturer's endurance estimate has reached its rated limit."),
    "power_mode_unavailable": ("Diskin güç durumu doğrulanamadı.", "The drive power state could not be verified."),
    "sleeping": ("Uyuyan disk uyandırılmadı.", "The sleeping drive was left in standby."),
    "permission_denied": ("Bu aygıtı sorgulamak için işletim sistemi yetkisi gerekiyor.", "The operating system requires authorization to query this device."),
    "missing_tool": ("Bu diski sorgulamak için gerekli araç bulunamadı.", "The tool needed to query this drive is unavailable."),
    "timeout": ("Disk sorgusu zaman aşımına uğradı.", "The drive query timed out."),
    "invalid_json": ("Depolama aracının yanıtı okunamadı.", "The storage tool returned an unreadable response."),
    "unsupported": ("Aygıt veya bağlantı köprüsü SMART verisi sunmuyor.", "The device or its bridge does not provide SMART data."),
    "device_disconnected": ("Disk bağlantısı kesilmiş olabilir.", "The drive may have been disconnected."),
    "self_test_failed": ("Diskin öz testi başarısız oldu.", "The drive reported a failed self-test."),
    "new_media_errors": ("Son ölçümden beri yeni medya hataları oluştu.", "New media errors appeared since the previous measurement."),
    "new_pending_sectors": ("Son ölçümden beri bekleyen sektör sayısı arttı.", "Pending sectors increased since the previous measurement."),
}
_TESTS = {"short": ("Kısa", "Short"), "extended": ("Uzun", "Extended"),
          "long": ("Uzun", "Extended"), "conveyance": ("Taşıma", "Conveyance"),
          "abort": ("Testi iptal et", "Abort test")}


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(timezone.utc)


class StorageHealthPageController:
    def __init__(self, window, container: Gtk.Box, *, service=None, history=None):
        self.window = window
        self.container = container
        self.service = service if service is not None else StorageHealthService()
        home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        self.history = history if history is not None else HealthHistory(home / "zorin-desktop-studio" / "disk-health.json")
        self.devices: list[PhysicalDevice] = []
        self.snapshots: dict[str, HealthSnapshot] = {}
        self.records: dict[str, list[dict]] = {}
        self.selected_id: str | None = None
        self._busy = False
        self._inventoried = False
        self._started = False
        self._active = False
        self._closed = threading.Event()
        self._pending_measurement = False
        self._monitor = None
        self._monitor_source = self._timer = self._test_timer = 0
        self._last_error = False
        self._test_feedback = ""
        self._tab_key = "summary"
        self._history_metric = "temperature_c"
        self._history_days = "7"
        self._drive_columns = 2
        self._drive_layout_pending = False
        self._build()

    def _tr(self, turkish: str, english: str) -> str:
        return turkish if self.window.preferences.language == "tr" else english

    def _build(self) -> None:
        self.refresh_button = compact_button("", "view-refresh-symbolic")
        self.refresh_button.get_style_context().add_class("suggested-action")
        self.refresh_button.connect("clicked", lambda _button: self._measure_all())
        self.deep_diag_button = compact_button("", "system-search-symbolic")
        self.deep_diag_button.connect("clicked", lambda _button: self._open_deep_diagnostics_dialog())
        self.export_button = compact_button("", "document-save-as-symbolic")
        self.export_button.connect("clicked", lambda _button: self._export_dialog())
        self.settings_button = compact_button("", "emblem-system-symbolic")
        self.settings_button.connect("clicked", lambda _button: self._monitor_dialog())
        self.help_button = Gtk.Button()
        self.help_button.set_image(Gtk.Image.new_from_icon_name("help-about-symbolic", Gtk.IconSize.BUTTON))
        self.help_button.set_tooltip_text(self._tr("Disk Sağlığı yardımı", "Disk Health help"))
        self.help_button.connect("clicked", lambda _b: self.window.open_help_topic("disk_health") if hasattr(self.window, "open_help_topic") else None)
        self.header = StudioPageHeader(
            actions=(self.refresh_button, self.deep_diag_button, self.export_button, self.settings_button, self.help_button)
        )
        self.container.pack_start(self.header, False, False, 0)

        self.drive_choices = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=12)
        self.drive_choices.set_hexpand(True)
        self.container.pack_start(self.drive_choices, False, False, 0)
        self.container.connect("size-allocate", self._on_resize)

        self.selector = Gtk.ComboBoxText()
        self.selector.set_hexpand(True)
        self.selector.connect("changed", self._select_drive)
        self.container.pack_start(self.selector, False, False, 0)
        self.feedback = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.spinner = Gtk.Spinner(no_show_all=True)
        self.feedback.pack_start(self.spinner, False, False, 0)
        self.feedback_label = Gtk.Label(xalign=0, wrap=True)
        self.feedback_label.get_style_context().add_class("dim-label")
        self.feedback.pack_start(self.feedback_label, True, True, 0)
        self.container.pack_start(self.feedback, False, False, 0)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.body_scroll = Gtk.ScrolledWindow()
        self.body_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.body_scroll.set_propagate_natural_height(False)
        self.body_scroll.set_min_content_height(1)
        self.body_scroll.add(self.body)
        self.container.pack_start(self.body_scroll, True, True, 0)
        self.refresh_texts()

    def _selected(self) -> PhysicalDevice | None:
        return next((device for device in self.devices if device.identity == self.selected_id), None)

    def warning_count(self) -> int:
        return sum(snapshot.status.value in {"attention", "critical"} for snapshot in self.snapshots.values())

    def summary_text(self) -> str:
        if not self._inventoried:
            return self._tr("Disk envanteri yükleniyor…", "Loading drive inventory…")
        if self._last_error and not self.devices:
            return self._tr("Disk envanteri okunamadı.", "Drive inventory could not be read.")
        count = len(self.devices)
        if not count:
            return self._tr("Fiziksel disk bulunamadı.", "No physical drives found.")
        known = [snap for snap in self.snapshots.values() if snap.status.value in {"healthy", "attention", "critical"}]
        alerts = sum(snap.status.value == "critical" for snap in known)
        temperatures = [snap.temperature_c for snap in known if snap.temperature_c is not None]
        text = self._tr(f"{count} fiziksel disk · {len(known)} ölçüldü", f"{count} physical drives · {len(known)} measured")
        if alerts:
            text += self._tr(f" · {alerts} kritik", f" · {alerts} critical")
        elif self.warning_count():
            text += self._tr(f" · {self.warning_count()} uyarı", f" · {self.warning_count()} with alerts")
        if temperatures:
            text += f" · {max(temperatures):.0f} °C"
        return text

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        try:
            self._monitor = Gio.File.new_for_path("/dev").monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", self._device_event)
        except GLib.Error:
            pass
        self._configure_timer()
        if not self._inventoried:
            self._scan(measure=self._active)

    def open_page(self) -> None:
        self._active = True
        selected = self._selected()
        if not self._inventoried or (selected is not None and selected.identity not in self.snapshots):
            self._scan(measure=True)
        self._sync_test_timer()

    def leave_page(self) -> None:
        self._active = False
        self._sync_test_timer()

    def _sync_test_timer(self) -> None:
        snapshot = self.snapshots.get(self.selected_id)
        running = self._active and snapshot is not None and snapshot.self_test_status == "running"
        if running and not self._test_timer:
            self._test_timer = GLib.timeout_add_seconds(12, self._poll_test)
        elif not running and self._test_timer:
            GLib.source_remove(self._test_timer)
            self._test_timer = 0

    def _poll_test(self) -> bool:
        if not self._busy:
            self._scan(measure=True)
        return GLib.SOURCE_CONTINUE

    def _device_event(self, _monitor, file, _other, event) -> None:
        if event not in (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.DELETED,
                         Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.MOVED_OUT):
            return
        if _BLOCK_NAME.fullmatch(file.get_basename() or ""):
            if self._monitor_source:
                GLib.source_remove(self._monitor_source)
            self._monitor_source = GLib.timeout_add(700, self._on_hotplug)

    def _on_hotplug(self) -> bool:
        if self._busy:
            return GLib.SOURCE_CONTINUE
        self._monitor_source = 0
        self._scan()
        return GLib.SOURCE_REMOVE

    def _configure_timer(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        interval = self.window.preferences.disk_health_interval
        if interval:
            self._timer = GLib.timeout_add_seconds(interval * 60, self._auto_measure)

    def _measure_all(self) -> None:
        self._test_feedback = ""
        self._scan(measure=True, all_drives=True)

    def _auto_measure(self) -> bool:
        if not self._busy:
            self._scan(measure=True, all_drives=True, scheduled=True)
        return GLib.SOURCE_CONTINUE

    def cleanup(self) -> None:
        self._closed.set()
        for source in (self._monitor_source, self._timer, self._test_timer):
            if source:
                GLib.source_remove(source)
        self._monitor_source = self._timer = self._test_timer = 0
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None

    def _run(self, worker, on_complete) -> None:
        if self._busy or self._closed.is_set():
            return
        self._busy = True
        self._sync_state()

        def run_worker():
            try:
                result = worker()
            except Exception as exc:
                _LOG.warning("Disk health operation failed (%s)", type(exc).__name__)
                result = None
            if not self._closed.is_set():
                GLib.idle_add(finish, result)

        def finish(result):
            if not self._closed.is_set():
                self._busy = False
                self._last_error = result is None
                on_complete(result)
                self._sync_state()
                if self._pending_measurement:
                    self._pending_measurement = False
                    if self._active:
                        self.open_page()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=run_worker, name="disk-health", daemon=True).start()

    def _scan(self, *, measure: bool = False, all_drives: bool = False, authorized: bool = False, scheduled: bool = False) -> None:
        if self._busy:
            self._pending_measurement |= measure
            return
        selected = self.selected_id

        def load():
            devices = self.service.devices()
            chosen = next((drive for drive in devices if drive.identity == selected), devices[0] if devices else None)
            targets = devices if all_drives else [chosen] if measure and chosen else []
            results = []
            for drive in targets:
                if self._closed.is_set():
                    break
                if scheduled and drive.transport == "usb" and drive.kind != "ssd":
                    continue
                previous = self.history.load(drive.identity)
                snapshot = self.service.inspect_authorized(drive) if authorized else self.service.inspect(drive)
                try:
                    if drive.persistent_identity:
                        self.history.append(snapshot)
                    rows = self.history.load(drive.identity)
                except OSError:
                    rows = previous
                # A read from the UDisks cache is the same sample until its timestamp changes.
                prior = self.snapshots.get(drive.identity)
                last = previous[-1] if previous else prior.to_dict() if prior is not None else None
                results.append((snapshot, last, rows))
            return devices, results

        def loaded(result):
            self._inventoried = True
            if result is not None:
                self.devices, readings = result
                present = {drive.identity for drive in self.devices}
                self.snapshots = {key: value for key, value in self.snapshots.items() if key in present}
                self.records = {key: value for key, value in self.records.items() if key in present}
                for snapshot, previous, history in readings:
                    self.snapshots[snapshot.identity] = snapshot
                    self.records[snapshot.identity] = history
                    self._announce(snapshot, previous)
                if self._selected() is None:
                    self.selected_id = self.devices[0].identity if self.devices else None
            self._populate_selector()
            self._sync_test_timer()
            self._render_details()
            self.window.refresh_storage_summary()

        self._run(load, loaded)

    def _announce(self, snapshot, previous) -> None:
        last = previous or {}
        critical = snapshot.status.value == "critical" and last.get("status") != "critical"
        deltas = []
        for field, code in (("media_errors", "new_media_errors"), ("pending_sectors", "new_pending_sectors")):
            before, after = last.get(field), getattr(snapshot, field)
            if type(before) is int and type(after) is int and after > before:
                deltas.append(code)
        previous_warnings = set(last.get("warnings", ()))
        new_warnings = [
            code for code in ("nvme_temperature", "nvme_spare", "self_test_failed")
            if code in snapshot.warnings and code not in previous_warnings
        ]
        if critical or deltas or new_warnings:
            drive = next((device for device in self.devices if device.identity == snapshot.identity), None)
            model = drive.model if drive else self._tr("Fiziksel disk", "Physical drive")
            try:
                self.window.history_store.record(
                    category="disk_health", action="health_alert", target=model,
                    status="failed" if critical else "partial",
                    detail=" ".join(self._warning_text(code) for code in deltas + new_warnings),
                )
            except (OSError, ValueError):
                _LOG.warning("Could not record drive health alert")
            if self.window.preferences.disk_health_notifications:
                self._notify(model, self._warning_text((deltas + new_warnings)[0]) if deltas or new_warnings
                             else self._tr("Kritik disk sağlığı uyarısı.", "Critical disk health alert."))

    def _notify(self, model: str, message: str) -> None:
        def ready(_source, result):
            if self._closed.is_set():
                return
            try:
                bus = Gio.bus_get_finish(result)
            except GLib.Error:
                return
            params = GLib.Variant("(susssasa{sv}i)", ("Desktop Studio", 0, "drive-harddisk",
                                    model, message, [], {}, -1))
            bus.call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                     "org.freedesktop.Notifications", "Notify", params, None,
                     Gio.DBusCallFlags.NONE, 3000, None, None)
        Gio.bus_get(Gio.BusType.SESSION, None, ready)

    def _select_drive(self, selector: Gtk.ComboBoxText) -> None:
        selected = selector.get_active_id()
        if not selected or selected == self.selected_id:
            return
        self.selected_id = selected
        self._test_feedback = ""
        self._sync_test_timer()
        self._render_details()
        self._sync_state()
        if selected not in self.snapshots:
            self._scan(measure=True)

    def _choose_drive(self, _button, identity):
        if identity == self.selected_id:
            return
        self.selected_id = identity
        self._test_feedback = ""
        self._sync_test_timer()
        self._render_drive_choices()
        self._render_details()
        self._sync_state()
        if identity not in self.snapshots:
            self._scan(measure=True)

    def _on_resize(self, _widget, allocation):
        if self.devices:
            width = allocation.width if allocation.width > 0 else self.container.get_allocated_width()
            compact = width < 650 or len(self.devices) > 4
            self.drive_choices.set_visible(len(self.devices) > 1 and not compact)
            self.selector.set_visible(len(self.devices) > 1 and compact)
            columns = 3 if width >= 1050 and len(self.devices) >= 3 else 2
            if not compact and (columns != self._drive_columns or not self.drive_choices.get_children()) and not self._drive_layout_pending:
                self._drive_layout_pending = True
                GLib.idle_add(self._reflow_drive_choices)

    def _reflow_drive_choices(self):
        self._drive_layout_pending = False
        self._render_drive_choices()
        return GLib.SOURCE_REMOVE

    def _render_drive_choices(self):
        for child in self.drive_choices.get_children():
            self.drive_choices.remove(child)
        width = self.container.get_allocated_width()
        columns = 3 if width >= 1050 and len(self.devices) >= 3 else 2
        self._drive_columns = columns
        for index, device in enumerate(self.devices if len(self.devices) > 1 else ()):
            snapshot = self.snapshots.get(device.identity)
            detail = f"{self._format(device.size_bytes, 'bytes')} · {self._drive_kind(device)}"
            if device.system_disk:
                detail += " · " + self._tr("Sistem", "System")
            status, role = self._state(snapshot)
            if snapshot and snapshot.temperature_c is not None:
                detail += f" · {snapshot.temperature_c:.0f} °C"
            card = SelectableDriveCard(device.model or device.name, detail, status,
                                       selected=device.identity == self.selected_id,
                                       on_select=lambda ident=device.identity: self._choose_drive(None, ident),
                                       icon_name="drive-harddisk-solidstate-symbolic" if device.kind.casefold() in {"ssd", "nvme"} else "drive-harddisk-symbolic")
            card.set_tooltip_text(device.model or device.name)
            card.set_hexpand(True)
            self.drive_choices.attach(card, index % columns, index // columns, 1, 1)
        self.drive_choices.show_all()
        width = self.container.get_allocated_width()
        compact = width < 650 or len(self.devices) > 4
        multiple = len(self.devices) > 1
        self.drive_choices.set_visible(multiple and not compact)
        self.selector.set_visible(multiple and compact)

    def _populate_selector(self) -> None:
        self.selector.handler_block_by_func(self._select_drive)
        self.selector.remove_all()
        for device in self.devices:
            snapshot = self.snapshots.get(device.identity)
            state = self._state(snapshot)[0] if snapshot else self._tr("Ölçülmedi", "Not measured")
            model = device.model or device.name or device.path
            kind = self._drive_kind(device)
            temperature = f" · {snapshot.temperature_c:.0f} °C" if snapshot and snapshot.temperature_c is not None else ""
            self.selector.append(device.identity, f"{model} · {self._format(device.size_bytes, 'bytes')} · {kind} · {state}{temperature}")
        self.selector.set_active_id(self.selected_id or "")
        self.selector.handler_unblock_by_func(self._select_drive)
        self._render_drive_choices()

    def _drive_kind(self, device: PhysicalDevice) -> str:
        names = {"nvme": "NVMe", "ssd": "SSD", "hdd": "HDD", "emmc": "eMMC", "scsi": "SCSI", "sas": "SAS"}
        return names.get(device.kind.casefold(), self._tr("Disk", "Drive"))

    def _state(self, snapshot):
        turkish, english, role = _STATES.get(snapshot.status.value if snapshot else "unknown", _STATES["unknown"])
        return self._tr(turkish, english), role

    def _format(self, value, unit="count") -> str:
        if value is None:
            return "—"
        if unit == "temperature":
            return f"{self._number(value)} °C"
        if unit == "percent":
            number = self._number(value, 0 if float(value).is_integer() else 1)
            return self._tr(f"%{number}", f"{number}%")
        if unit == "hours":
            return f"{self._number(value)} {self._tr('saat', 'h')}"
        if unit == "seconds":
            return f"{self._number(value)} {self._tr('sn', 's')}"
        if unit == "minutes":
            return f"{self._number(value)} {self._tr('dk', 'min')}"
        if unit == "bytes":
            for size, label in ((10**15, "PB"), (10**12, "TB"), (10**9, "GB"), (10**6, "MB")):
                if value >= size:
                    return f"{self._number(value / size, 2)} {label}"
            return f"{self._number(value)} B"
        return self._number(value) if isinstance(value, (float, int)) else str(value)

    def _number(self, value: float | int, decimals: int = 0) -> str:
        rendered = f"{value:,.{decimals}f}"
        return rendered.translate(str.maketrans({",": ".", ".": ","})) if self.window.preferences.language == "tr" else rendered

    def _axis_value(self, value: float, step: float, unit: str) -> str:
        decimals = 0 if step >= 1 else min(4, max(1, math.ceil(-math.log10(step))))
        if unit == "bytes":
            for size, label in ((10**15, "PB"), (10**12, "TB"), (10**9, "GB"), (10**6, "MB")):
                if max(abs(value), step) >= size:
                    scaled_step = step / size
                    digits = 0 if scaled_step >= 1 else min(4, max(1, math.ceil(-math.log10(scaled_step))))
                    return f"{self._number(value / size, digits)} {label}"
            return f"{self._number(value, decimals)} B"
        suffix = {"temperature": " °C", "percent": "%", "hours": self._tr(" saat", " h")}.get(unit, "")
        return f"{self._number(value, decimals)}{suffix}"

    def _average_value(self, value: float, unit: str) -> str:
        if unit == "temperature":
            return f"{self._number(value, 1)} °C"
        if unit == "percent":
            number = self._number(value, 1)
            return self._tr(f"%{number}", f"{number}%")
        if unit in {"hours", "minutes", "seconds"}:
            suffix = {"hours": self._tr("saat", "h"), "minutes": self._tr("dk", "min"),
                      "seconds": self._tr("sn", "s")}[unit]
            return f"{self._number(value, 1)} {suffix}"
        if unit == "count":
            return self._number(value, 1)
        return self._format(value, unit)

    def _warning_text(self, code: str) -> str:
        if code in _WARNINGS:
            return self._tr(*_WARNINGS[code])
        return self._tr("Aygıt bir sağlık uyarısı bildirdi. Teknik ayrıntıları inceleyin.",
                        "The device reported a health warning. See technical details.")

    def _sync_state(self) -> None:
        self.refresh_button.set_sensitive(not self._busy)
        self.export_button.set_sensitive(not self._busy and self.selected_id in self.snapshots)
        self.selector.set_sensitive(bool(self.devices) and not self._busy)
        if self._busy:
            self.spinner.show()
            self.spinner.start()
            message = self._tr("Disk bilgileri okunuyor…", "Reading drive information…")
        else:
            self.spinner.stop()
            self.spinner.hide()
            if self._last_error:
                message = self._tr("Disk işlemi tamamlanamadı. Yeniden deneyin.", "The drive operation failed. Try again.")
            elif self._test_feedback:
                message = self._test_feedback
            elif self.selected_id in self.snapshots:
                timestamp = _instant(self.snapshots[self.selected_id].measured_at).astimezone().strftime("%Y-%m-%d %H:%M:%S")
                if self.snapshots[self.selected_id].status.value in {"healthy", "attention", "critical"}:
                    message = self._tr(f"Son ölçüm · {timestamp}", f"Last measurement · {timestamp}")
                else:
                    message = self._tr(f"Son sorgu · {timestamp}", f"Last attempt · {timestamp}")
            else:
                message = self.summary_text()
        self.feedback_label.set_text(message)

    def refresh_texts(self) -> None:
        self.header.set_texts(t(self.window.preferences.language, "disk_health_title"),
                              self._tr("Fiziksel diskleri, SMART ölçümlerini ve öz test sonuçlarını inceleyin.",
                                       "Inspect physical drives, SMART measurements and self-test results."))
        self.refresh_button.set_label(self._tr("Tüm diskleri ölç", "Measure all drives"))
        self.deep_diag_button.set_label(self._tr("Derinlemesine tanıla", "Deep diagnostics"))
        self.export_button.set_label(self._tr("Dışa aktar", "Export"))
        self.settings_button.set_label(self._tr("İzleme", "Monitoring"))
        self.selector.get_accessible().set_name(self._tr("Fiziksel disk", "Physical drive"))
        self._populate_selector()
        self._render_details()
        self._sync_state()

    def _metric(self, snapshot, key):
        return getattr(snapshot, key, None) if getattr(snapshot, key, None) is not None else getattr(snapshot, "metrics", {}).get(key)

    def _label(self, key):
        turkish, english, unit = _METRICS[key]
        return self._tr(turkish, english), unit

    def _append_tab(self, notebook, keys, key, label, child):
        keys.append(key)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_propagate_natural_height(False)
        scroller.set_min_content_height(1)
        scroller.add(child)
        notebook.append_page(scroller, Gtk.Label(label=label))

    def _render_details(self) -> None:
        for child in self.body.get_children():
            child.destroy()
        drive = self._selected()
        if drive is None:
            return
        snapshot = self.snapshots.get(drive.identity)
        identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        icon = Gtk.Image.new_from_icon_name("drive-harddisk-solidstate-symbolic" if drive.kind.casefold() in {"ssd", "nvme"} else "drive-harddisk-symbolic", Gtk.IconSize.DIALOG)
        identity.pack_start(icon, False, False, 0)
        identity_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title = Gtk.Label(label=drive.model or drive.name, xalign=0)
        title.get_style_context().add_class("ds-page-title")
        identity_text.pack_start(title, False, False, 0)
        connection = f"{self._format(drive.size_bytes, 'bytes')} · {self._drive_kind(drive)}"
        if drive.transport:
            connection += " · " + drive.transport.upper()
        identity_text.pack_start(Gtk.Label(label=connection, xalign=0), False, False, 0)
        if snapshot is not None:
            state, role = self._state(snapshot)
            badge = status_badge(state, role)
            badge.set_halign(Gtk.Align.START)
            identity_text.pack_start(badge, False, False, 0)
        identity.pack_start(identity_text, True, True, 0)
        if len(self.devices) == 1:
            self.body.pack_start(identity, False, False, 0)
        notebook = Gtk.Notebook(scrollable=True)
        notebook.set_show_border(False)
        self.body.pack_start(notebook, True, True, 0)
        keys = []
        self._append_tab(notebook, keys, "summary", self._tr("Genel Bakış", "Overview"), self._summary(drive, snapshot))
        if snapshot is not None:
            attributes = self._attributes(snapshot)
            if attributes or snapshot.status.value in {"healthy", "attention", "critical"}:
                self._append_tab(notebook, keys, "smart", self._tr("SMART Verileri", "SMART Data"),
                                 self._attribute_page(attributes) if attributes else self._metric_page(snapshot))
        self._append_tab(notebook, keys, "history", self._tr("Geçmiş", "History"), self._history_page(drive))
        if snapshot is not None:
            tests = self._self_tests(drive, snapshot)
            if tests is not None:
                self._append_tab(notebook, keys, "tests", self._tr("Öz Testler", "Self-tests"), tests)
        if drive.partitions or drive.mountpoints:
            self._append_tab(notebook, keys, "partitions", self._tr("Bölümler", "Partitions"), self._partition_page(drive))
        if snapshot is not None and snapshot.raw:
            self._append_tab(notebook, keys, "technical", self._tr("Teknik Ayrıntılar", "Technical Details"), self._technical(drive, snapshot))
        self.body.show_all()
        if self._tab_key in keys:
            notebook.set_current_page(keys.index(self._tab_key))
        notebook.connect("switch-page", self._tab_changed, keys)

    def _tab_changed(self, _notebook, _page, index, keys):
        self._tab_key = keys[index]

    @staticmethod
    def _content_box():
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=14)

    def _summary(self, drive, snapshot):
        page = self._content_box()
        if snapshot is not None:
            state, role = self._state(snapshot)
            page.pack_start(StatusRow(self._tr("Sürücü durumu", "Drive status"), state,
                                      "danger" if role == "error" else role), False, False, 0)
            used = self._metric(snapshot, "percentage_used")
            cards: list[Gtk.Widget] = []
            if used is not None:
                remaining = max(0, 100 - used)
                ring_text = self._format(remaining, "percent")
                endurance = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                endurance.get_style_context().add_class("ds-metric-card")
                endurance.set_hexpand(True)
                ring = UsageRing(remaining, ring_text, 96)
                ring.set_valign(Gtk.Align.CENTER)
                ring.get_style_context().add_class("ds-chart")
                ring_labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
                ring_labels.set_valign(Gtk.Align.CENTER)
                heading = Gtk.Label(label=self._tr("Tahmini dayanıklılık", "Estimated endurance"), xalign=0, wrap=True)
                heading.get_style_context().add_class("ds-card-title")
                ring_labels.pack_start(heading, False, False, 0)
                value_lbl = Gtk.Label(label=ring_text, xalign=0)
                value_lbl.get_style_context().add_class("ds-metric-value")
                ring_labels.pack_start(value_lbl, False, False, 0)
                consumed = self._format(used, "percent")
                note = Gtk.Label(label=self._tr(f"Üretici tahmini · {consumed} tüketildi",
                                                f"Manufacturer estimate · {consumed} consumed"), xalign=0, wrap=True)
                note.get_style_context().add_class("ds-secondary-text")
                ring_labels.pack_start(note, False, False, 0)
                endurance.pack_start(ring, False, False, 0)
                endurance.pack_start(ring_labels, True, True, 0)
                cards.append(endurance)
            temperature = self._metric(snapshot, "temperature_c")
            if temperature is not None:
                temperature_card = MetricCard(self._tr("Sıcaklık", "Temperature"), "sensors-temperature-symbolic",
                                               self._format(temperature, "temperature"),
                                               self._tr("Sürücü ölçümü", "Drive measurement"))
                cards.append(temperature_card)
            for key, icon in (("data_written_bytes", "document-save-symbolic"), ("power_on_hours", "preferences-system-time-symbolic")):
                value = self._metric(snapshot, key)
                if value is not None:
                    label, unit = self._label(key)
                    cards.append(MetricCard(label, icon, self._format(value, unit)))
            if cards:
                grid = Gtk.Grid(column_homogeneous=True, column_spacing=14, row_spacing=14)
                grid.set_hexpand(True)
                for index, card in enumerate(cards):
                    card.set_hexpand(True)
                    card.set_valign(Gtk.Align.FILL)
                    grid.attach(card, index % 2, index // 2, 1, 1)
                grid._ds_columns = 2
                grid._ds_pending = False
                grid.connect("size-allocate", self._reflow_metric_grid, cards)
                page.pack_start(grid, False, False, 0)
            warnings = list(dict.fromkeys(self._warning_text(code) for code in snapshot.warnings))
            if warnings:
                content = "\n".join(warnings)
                if snapshot.status.value == "critical":
                    content += "\n" + self._tr("Önemli dosyaları en kısa sürede yedekleyin.", "Back up important files as soon as possible.")
                page.pack_start(inline_banner(content, role="warning", language=self.window.preferences.language), False, False, 0)
            if snapshot.status.value in {"permission_required", "unsupported", "unknown"} and not warnings:
                if snapshot.status.value == "permission_required":
                    text = self._warning_text("permission_denied")
                elif snapshot.status.value == "unsupported":
                    text = self._warning_text("unsupported")
                else:
                    text = self._tr("Disk sağlık verisi alınamadı.", "Drive health data could not be read.")
                page.pack_start(Gtk.Label(label=text, wrap=True, xalign=0), False, False, 0)
            if snapshot.status.value == "permission_required" and drive.persistent_identity and hasattr(self.service, "inspect_authorized"):
                authorize = Gtk.Button(label=self._tr("Yetki iste ve ölç", "Authorize measurement"), halign=Gtk.Align.START)
                authorize.connect("clicked", lambda _button: self._scan(measure=True, authorized=True))
                page.pack_start(authorize, False, False, 0)
            if "missing_tool" in snapshot.warnings:
                page.pack_start(Gtk.Label(
                    label=self._tr("Aranacak paketler · smartmontools, nvme-cli", "Packages to search for · smartmontools, nvme-cli"),
                    wrap=True, xalign=0,
                ), False, False, 0)
                source = Gtk.Button(label=self._tr("SourceDock’ta araçları ara", "Find tools in SourceDock"), halign=Gtk.Align.START)
                source.connect("clicked", lambda _button: self.window.request_sourcedock("open"))
                page.pack_start(source, False, False, 0)
        else:
            page.pack_start(Gtk.Label(label=self._tr("Bu disk henüz ölçülmedi.", "This drive has not been measured."),
                                      wrap=True, xalign=0), False, False, 0)

        kind = self._drive_kind(drive)
        interface = drive.transport.upper()
        type_label = f"{kind} · {interface}" if interface and interface.casefold() != kind.casefold() else kind
        device_rows = [
            (self._tr("Model", "Model"), drive.model or drive.name),
            (self._tr("Üretici", "Manufacturer"), drive.vendor),
            (self._tr("Kapasite", "Capacity"), self._format(drive.size_bytes, "bytes")),
            (self._tr("Tür ve arayüz", "Type and interface"), type_label),
            (self._tr("Sistem diski", "System drive"), self._tr("Evet", "Yes") if drive.system_disk else ""),
            (self._tr("Çıkarılabilir", "Removable"), self._tr("Evet", "Yes") if drive.removable else ""),
        ]
        reliability_rows = []
        if snapshot is not None:
            if snapshot.status.value in {"healthy", "attention", "critical", "unsupported"}:
                support = self._tr("Desteklenmiyor", "Unsupported") if snapshot.status.value == "unsupported" else self._tr("Destekleniyor", "Supported")
                reliability_rows.append((self._tr("SMART desteği", "SMART support"), support))
            for key in ("available_spare", "power_cycles", "media_errors"):
                value = self._metric(snapshot, key)
                if value is not None:
                    label, unit = self._label(key)
                    reliability_rows.append((label, self._format(value, unit)))
        groups = Gtk.Grid(column_homogeneous=True, column_spacing=24, row_spacing=16)
        groups.set_hexpand(True)
        group_cards = [self._fact_group(self._tr("Cihaz bilgileri", "Device information"), device_rows),
                       self._fact_group(self._tr("Kullanım ve güvenilirlik", "Usage and reliability"), reliability_rows)]
        for column, group in enumerate(group_cards):
            groups.attach(group, column, 0, 1, 1)
        groups._ds_columns = 2
        groups._ds_pending = False
        groups.connect("size-allocate", self._reflow_metric_grid, group_cards)
        page.pack_start(groups, False, False, 0)
        if snapshot and self._metric(snapshot, "percentage_used") is not None:
            page.pack_start(Gtk.Label(xalign=0, wrap=True, label=self._tr(
                "Dayanıklılık üreticinin tahminidir. %100 tüketim, tek başına anlık arıza anlamına gelmez.",
                "Endurance is the manufacturer's estimate. Reaching 100% used does not indicate immediate failure.",
            )), False, False, 0)
        page.pack_start(Gtk.Label(xalign=0, wrap=True, label=self._tr(
            "SMART bütün disk arızalarını önceden belirleyemez.",
            "SMART cannot predict every drive failure.",
        )), False, False, 0)
        return page

    def _reflow_metric_grid(self, grid: Gtk.Grid, allocation, cards: list[Gtk.Widget],
                            wide_columns: int = 2, narrow_columns: int = 1, breakpoint: int = 650) -> None:
        columns = narrow_columns if allocation.width < breakpoint else wide_columns
        if columns == grid._ds_columns or grid._ds_pending:
            return
        grid._ds_pending = True

        def apply() -> bool:
            grid._ds_pending = False
            if columns == grid._ds_columns:
                return GLib.SOURCE_REMOVE
            for card in cards:
                grid.remove(card)
            for index, card in enumerate(cards):
                grid.attach(card, index % columns, index // columns, 1, 1)
            grid._ds_columns = columns
            grid.show_all()
            return GLib.SOURCE_REMOVE

        GLib.idle_add(apply)

    def _fact_group(self, title: str, rows: list[tuple[str, str]]) -> Gtk.Box:
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        heading = Gtk.Label(label=title, xalign=0)
        heading.get_style_context().add_class("ds-section-title")
        group.pack_start(heading, False, False, 0)
        for label, value in rows:
            if not value:
                continue
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            key = Gtk.Label(label=label, xalign=0)
            key.get_style_context().add_class("ds-secondary-text")
            key.set_size_request(130, -1)
            fact = Gtk.Label(label=value, xalign=0, wrap=True, selectable=True)
            line.pack_start(key, False, False, 0)
            line.pack_start(fact, True, True, 0)
            group.pack_start(line, False, False, 0)
        if not any(value for _, value in rows):
            group.pack_start(Gtk.Label(label=self._tr("Ölçüm yok", "No measurement"), xalign=0), False, False, 0)
        return group

    def _metric_page(self, snapshot):
        page = self._content_box()
        group = settings_group()
        for key in _METRICS:
            value = self._metric(snapshot, key)
            if value is not None:
                label, unit = self._label(key)
                group.pack_start(information_row(label, self._format(value, unit)), False, False, 0)
        if group.get_children():
            page.pack_start(group, False, False, 0)
        else:
            page.pack_start(Gtk.Label(
                label=self._tr("Aygıt yalnızca genel sağlık durumu sağlıyor.", "The drive provides only an overall health status."),
                xalign=0, wrap=True,
            ), False, False, 0)
        return page

    def _attributes(self, snapshot):
        attributes = snapshot.raw.get("ata_smart_attributes")
        if not isinstance(attributes, dict):
            return []
        table = attributes.get("table", ())
        return [row for row in table if isinstance(row, dict)] if isinstance(table, list) else []

    def _attribute_page(self, attributes):
        page = self._content_box()
        store = Gtk.ListStore(str, str, str, str, str, str, str, str)
        for row in attributes:
            raw = row.get("raw", {})
            raw_value = raw.get("string", raw.get("value", "—")) if isinstance(raw, dict) else raw
            failure = row.get("when_failed")
            status = self._tr("Eşik ihlali", "Threshold exceeded") if failure in {"now", "past"} else "—"
            attribute = str(row.get("name", "")).lower().replace("_", "-")
            key = next((key for key, name in ATA_METRICS.items() if name == attribute), None)
            description = self._label(key)[0] if key else self._tr("Üreticiye özgü SMART alanı", "Vendor-specific SMART attribute")
            store.append(tuple(str(value) for value in (
                row.get("id", ""), row.get("name", ""), row.get("value", "—"), row.get("worst", "—"),
                row.get("thresh", "—"), raw_value, status, description,
            )))
        table = Gtk.TreeView(model=store)
        for index, (turkish, english) in enumerate((
            ("Kimlik", "ID"), ("Parametre", "Parameter"), ("Normalize", "Normalized"),
            ("En kötü", "Worst"), ("Eşik", "Threshold"), ("Ham", "Raw"), ("Durum", "Status"), ("Açıklama", "Description"),
        )):
            column = Gtk.TreeViewColumn(self._tr(turkish, english), Gtk.CellRendererText(), text=index)
            column.set_resizable(True)
            table.append_column(column)
        scroll = Gtk.ScrolledWindow(min_content_height=260)
        scroll.add(table)
        page.pack_start(scroll, True, True, 0)
        return page

    def _partition_page(self, drive):
        page = self._content_box()
        if drive.volumes:
            for volume in drive.volumes:
                page.pack_start(section_title(volume.path), False, False, 0)
                group = settings_group()
                for label, value in (
                    (self._tr("Dosya sistemi", "Filesystem"), volume.filesystem),
                    (self._tr("Bağlama noktaları", "Mount points"), "\n".join(volume.mountpoints)),
                    (self._tr("Kapasite", "Capacity"), self._format(volume.size_bytes, "bytes") if volume.size_bytes is not None else ""),
                    (self._tr("Kullanılan alan", "Used space"), self._format(volume.used_bytes, "bytes") if volume.used_bytes is not None else ""),
                    (self._tr("Boş alan", "Free space"), self._format(volume.free_bytes, "bytes") if volume.free_bytes is not None else ""),
                ):
                    if value:
                        group.pack_start(information_row(label, value), False, False, 0)
                page.pack_start(group, False, False, 0)
            return page
        group = settings_group()
        for label, values in (
            (self._tr("Bölümler", "Partitions"), drive.partitions),
            (self._tr("Bağlama noktaları", "Mount points"), drive.mountpoints),
            (self._tr("Dosya sistemleri", "Filesystems"), drive.filesystems),
        ):
            if values:
                group.pack_start(information_row(label, "\n".join(values)), False, False, 0)
        page.pack_start(group, False, False, 0)
        return page

    def _technical(self, drive, snapshot):
        page = self._content_box()
        serial = snapshot.raw.get("serial_number") or drive.serial
        technical_group = settings_group()
        technical_group.pack_start(information_row(self._tr("Aygıt yolu", "Device path"), drive.path), False, False, 0)
        if drive.firmware:
            technical_group.pack_start(information_row(self._tr("Donanım yazılımı", "Firmware"), drive.firmware), False, False, 0)
        if isinstance(serial, str) and serial:
            technical_group.pack_start(information_row(self._tr("Seri numarası", "Serial number"), serial), False, False, 0)
        page.pack_start(technical_group, False, False, 0)
        text = Gtk.TextView(monospace=True, editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        text.get_buffer().set_text(json.dumps(snapshot.raw, ensure_ascii=False, indent=2))
        scroll = Gtk.ScrolledWindow(min_content_height=300)
        scroll.add(text)
        page.pack_start(scroll, True, True, 0)
        return page

    def _history_page(self, drive):
        page = self._content_box()
        rows = self.records.get(drive.identity, ())
        if not drive.persistent_identity:
            page.pack_start(Gtk.Label(label=self._tr(
                "Bu diskte kalıcı kimlik bulunamadığı için geçmiş kaydedilmiyor.",
                "History is unavailable because this drive has no persistent identifier.",
            ), xalign=0, wrap=True), False, False, 0)
            return page
        if not rows:
            page.pack_start(Gtk.Label(label=self._tr("Kayıtlı ölçüm yok.", "No recorded measurements."),
                                      xalign=0, wrap=True), False, False, 0)
            return page
        metric = Gtk.ComboBoxText()
        for key in _HISTORY_METRICS:
            metric.append(key, self._label(key)[0])
        metric.set_active_id(self._history_metric)
        period = Gtk.ComboBoxText()
        for key, turkish, english in (("1", "24 saat", "24 hours"), ("7", "7 gün", "7 days"),
                                      ("30", "30 gün", "30 days"), ("0", "Tümü", "All time")):
            period.append(key, self._tr(turkish, english))
        period.set_active_id(self._history_days)
        metric.get_accessible().set_name(self._tr("Ölçüm türü", "Metric"))
        period.get_accessible().set_name(self._tr("Zaman aralığı", "Time range"))
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        metric.set_size_request(210, -1)
        toolbar.pack_start(metric, False, False, 0)
        toolbar.pack_start(period, False, False, 0)
        delete_menu = Gtk.MenuButton()
        delete_menu.set_image(Gtk.Image.new_from_icon_name("view-more-symbolic", Gtk.IconSize.BUTTON))
        delete_menu.set_tooltip_text(self._tr("Geçmiş işlemleri", "History actions"))
        delete_menu.get_accessible().set_name(self._tr("Geçmiş işlemleri", "History actions"))
        popover = Gtk.Popover.new(delete_menu)
        delete_action = Gtk.ModelButton(label=self._tr("Bu diskin geçmişini sil", "Delete this drive’s history"))
        delete_action.connect("clicked", lambda _button: self._delete_history(drive))
        popover.add(delete_action)
        delete_action.show()
        delete_menu.set_popover(popover)
        toolbar.pack_end(delete_menu, False, False, 0)
        page.pack_start(toolbar, False, False, 0)
        chart_title = Gtk.Label(xalign=0)
        chart_title.get_style_context().add_class("ds-section-title")
        chart_title.set_no_show_all(True)
        page.pack_start(chart_title, False, False, 0)
        coverage = Gtk.Label(xalign=0, wrap=True)
        coverage.get_style_context().add_class("ds-secondary-text")
        coverage.set_no_show_all(True)
        page.pack_start(coverage, False, False, 0)
        chart_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        chart_slot.set_no_show_all(True)
        page.pack_start(chart_slot, False, False, 0)
        stats = Gtk.Grid(column_homogeneous=True, column_spacing=12, row_spacing=10)
        stats.set_no_show_all(True)
        stat_values = []
        for index, (tr_label, en_label) in enumerate((("En düşük", "Low"), ("Ortalama", "Average"),
                                                       ("En yüksek", "High"), ("Son ölçüm", "Latest"))):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            heading = Gtk.Label(label=self._tr(tr_label, en_label), xalign=0)
            heading.get_style_context().add_class("ds-secondary-text")
            value = Gtk.Label(xalign=0)
            value.get_style_context().add_class("ds-card-title")
            box.pack_start(heading, False, False, 0)
            box.pack_start(value, False, False, 0)
            stats.attach(box, index, 0, 1, 1)
            stat_values.append((box, value))
        stats._ds_columns = 4
        stats._ds_pending = False
        stats.connect("size-allocate", self._reflow_metric_grid, [box for box, _ in stat_values], 4, 2, 650)
        page.pack_start(stats, False, False, 0)
        points = []
        point_state = Gtk.Label(xalign=0, wrap=True)
        point_state.set_no_show_all(True)
        page.pack_start(point_state, False, False, 0)

        def update(_control=None):
            key = self._history_metric = metric.get_active_id() or "temperature_c"
            days = self._history_days = period.get_active_id() or "7"
            now = datetime.now(timezone.utc)
            cutoff = now - timedelta(days=int(days)) if days != "0" else None
            points.clear()
            for record in rows:
                value = record.get(key, (record.get("metrics") or {}).get(key))
                try:
                    timestamp = _instant(record["measured_at"])
                except (KeyError, TypeError, ValueError):
                    continue
                if type(value) in {int, float} and (cutoff is None or timestamp >= cutoff):
                    points.append((timestamp.timestamp(), value))
            points.sort()
            for child in chart_slot.get_children():
                chart_slot.remove(child)
            chart_slot.set_visible(len(points) >= 2)
            stats.set_visible(len(points) >= 2)
            chart_title.set_visible(len(points) >= 2)
            coverage.set_visible(len(points) >= 2)
            point_state.set_visible(len(points) < 2)
            if len(points) == 0:
                point_state.set_text(self._tr("Bu aralıkta ölçüm yok.", "No measurements in this period."))
            elif len(points) == 1:
                point_state.set_text(self._tr("Tek ölçüm noktası · çizgi oluşturmak için ikinci ölçüm gerekir.",
                                              "One measurement point · a second measurement is needed to draw a line."))
            else:
                caption, unit = self._label(key)
                values = [value for _, value in points]
                average = sum(values) / len(values)
                unit_label = {"temperature": "°C", "percent": "%", "bytes": self._format(max(values), unit).split()[-1],
                              "count": self._tr("adet", "count")}.get(unit, self._tr("saat", "h") if unit == "hours" else unit)
                chart_title.set_text(f"{caption} · {unit_label}")
                domain_start = cutoff.timestamp() if cutoff is not None else points[0][0]
                domain_end = now.timestamp() if cutoff is not None else points[-1][0]
                if domain_end <= domain_start:
                    domain_end = domain_start + 3600
                date_fmt = "%d.%m %H:%M" if self.window.preferences.language == "tr" else "%m/%d %H:%M"
                first_date = datetime.fromtimestamp(points[0][0]).astimezone().strftime(date_fmt)
                last_date = datetime.fromtimestamp(points[-1][0]).astimezone().strftime(date_fmt)
                range_name = period.get_active_text() or ""
                coverage.set_text(self._tr(f"Seçilen aralık: {range_name} · Ölçümler: {first_date}–{last_date}",
                                           f"Selected range: {range_name} · Measurements: {first_date}–{last_date}"))
                for index, ((_, display), value) in enumerate(zip(stat_values, (min(values), average, max(values), values[-1]))):
                    display.set_text(self._average_value(value, unit) if index == 1 else self._format(value, unit))
                chart = HistoryChart(points.copy(), lambda value, u=unit: self._format(value, u),
                                     self._tr("Disk ölçüm geçmişi", "Drive measurement history"),
                                     lambda value: datetime.fromtimestamp(value).astimezone().strftime(
                                         date_fmt), domain=(domain_start, domain_end),
                                     axis_formatter=lambda value, step, u=unit: self._axis_value(value, step, u))
                chart.get_style_context().add_class("ds-chart")
                chart_slot.pack_start(chart, True, True, 0)
                chart.show()
                chart_slot.show()
                for box, _value in stat_values:
                    box.show_all()
                stats.show()
                chart_title.show()
                coverage.show()

        metric.connect("changed", update)
        period.connect("changed", update)
        update()
        return page

    def _confirm(self, title: str, detail: str, action: str) -> bool:
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.WARNING,
                                   buttons=Gtk.ButtonsType.NONE, text=title)
        dialog.format_secondary_text(detail)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(action, Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def _delete_history(self, drive):
        if self._busy or not self._confirm(self._tr("Disk geçmişi silinsin mi?", "Delete drive history?"),
                                          drive.model or drive.path, self._tr("Sil", "Delete")):
            return

        def complete(result):
            if result:
                self.records.pop(drive.identity, None)
                self._render_details()
        self._run(lambda: (self.history.delete(drive.identity), True)[1], complete)

    def _self_tests(self, drive, snapshot):
        options = getattr(snapshot, "self_test_options", {})
        status = getattr(snapshot, "self_test_status", "")
        progress = getattr(snapshot, "self_test_progress", None)
        logs = getattr(snapshot, "self_test_log", ())
        if not options and not status and not logs:
            return None
        page = self._content_box()
        labels = {
            "running": ("Çalışıyor", "Running"), "success": ("Başarılı", "Passed"), "failed": ("Başarısız", "Failed"),
            "aborted": ("İptal edildi", "Aborted"), "idle": ("Test çalışmıyor", "No test running"),
        }
        if status:
            text = self._tr(*labels.get(status, ("Sonuç teknik kayıtta", "See technical log for the result")))
            page.pack_start(section_title(text), False, False, 0)
        if type(progress) in {int, float} and 0 <= progress <= 100:
            page.pack_start(Gtk.ProgressBar(show_text=True, fraction=progress / 100), False, False, 0)
        if hasattr(self.service, "self_test"):
            group = settings_group()
            for action, duration in options.items():
                if action not in _TESTS:
                    continue
                text = self._tr(*_TESTS[action])
                description = self._format(duration, "minutes") if duration is not None else ""
                button = Gtk.Button(label=self._tr("İptal et", "Abort") if action == "abort" else self._tr("Başlat", "Start"))
                button.connect("clicked", lambda _button, key=action: self._request_test(drive, key))
                group.pack_start(setting_row(text, button, description), False, False, 0)
            page.pack_start(group, False, False, 0)
        if logs:
            expander = Gtk.Expander(label=self._tr("Önceki sonuçlar", "Previous results"))
            expander.add(Gtk.Label(label=json.dumps(logs, ensure_ascii=False, indent=2), selectable=True, xalign=0, wrap=True))
            page.pack_start(expander, False, False, 0)
        return page

    def _request_test(self, drive, action):
        if self._busy or not self._confirm(
            self._tr("Disk öz testini çalıştır", "Run a drive self-test") if action != "abort" else self._tr("Disk öz testini iptal et", "Abort a drive self-test"),
            self._tr("Test sırasında disk performansı düşebilir.", "Drive performance may decrease during the test."),
            self._tr("Onayla", "Confirm"),
        ):
            return

        def completed(result):
            success = result is True or getattr(result, "ok", False)
            self._test_feedback = self._tr(
                "Disk öz test isteği kabul edildi.", "The drive accepted the self-test request.",
            ) if success else self._tr(
                "Öz test isteği tamamlanamadı. Desteği ve erişim yetkisini kontrol edin.",
                "The self-test request failed. Check drive support and authorization.",
            )
            self.window.history_store.record(
                category="disk_health", action="disk_self_test", target=drive.model or drive.name,
                status="success" if success else "failed",
            )
            if not success and getattr(result, "code", None) == "permission_denied":
                self._test_feedback = self._warning_text("permission_denied")
            if success:
                self._scan(measure=True)
        self._run(lambda: self.service.self_test(drive, action), completed)

    def _monitor_dialog(self):
        dialog = Gtk.Dialog(title=self._tr("Disk izleme", "Drive monitoring"), transient_for=self.window, modal=True)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        area = dialog.get_content_area()
        area.set_spacing(12)
        area.set_border_width(16)
        interval = Gtk.ComboBoxText()
        for value in DISK_HEALTH_INTERVALS:
            interval.append(str(value), self._format(value, "minutes") if value else self._tr("Kapalı", "Off"))
        interval.set_active_id(str(self.window.preferences.disk_health_interval))
        interval.get_accessible().set_name(self._tr("Ölçüm sıklığı", "Measurement interval"))
        area.pack_start(Gtk.Label(label=self._tr("Uygulama açıkken ölçüm sıklığı", "Measurement interval while the app is open"),
                                  xalign=0, wrap=True), False, False, 0)
        area.pack_start(interval, False, False, 0)
        notifications = Gtk.CheckButton(label=self._tr("Yeni disk sağlığı uyarılarını bildir", "Notify about new drive health alerts"))
        notifications.set_active(self.window.preferences.disk_health_notifications)
        area.pack_start(notifications, False, False, 0)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            self.window.preferences.disk_health_interval = int(interval.get_active_id() or "0")
            self.window.preferences.disk_health_notifications = notifications.get_active()
            self.window._save_preferences()
            self._configure_timer()
        dialog.destroy()

    def _export_dialog(self):
        drive = self._selected()
        if drive is None or drive.identity not in self.snapshots:
            return
        dialog = Gtk.FileChooserDialog(title=self._tr("Disk raporunu dışa aktar", "Export drive report"),
                                       transient_for=self.window, action=Gtk.FileChooserAction.SAVE)
        dialog.set_do_overwrite_confirmation(True)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.ACCEPT)
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        formats = Gtk.ComboBoxText()
        for key, label in (("json", "JSON"), ("txt", "TXT"), ("csv", "CSV"), ("md", "Markdown")):
            formats.append(key, label)
        formats.set_active_id("json")
        formats.get_accessible().set_name(self._tr("Rapor biçimi", "Report format"))
        formats.connect("changed", lambda control: dialog.set_current_name(f"disk-health.{control.get_active_id()}"))
        dialog.set_current_name("disk-health.json")
        history = Gtk.CheckButton(label=self._tr("Ölçüm geçmişini ekle", "Include measurement history"))
        raw = Gtk.CheckButton(label=self._tr("Maskelenmiş ham SMART verisini ekle", "Include redacted raw SMART data"))
        for widget in (formats, history, raw):
            options.pack_start(widget, False, False, 0)
        options.show_all()
        dialog.set_extra_widget(options)
        response = dialog.run()
        destination = dialog.get_filename()
        kind = formats.get_active_id() or "json"
        include_history, include_raw = history.get_active(), raw.get_active()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT or not destination:
            return
        snapshot = self.snapshots[drive.identity]
        rows = self.records.get(drive.identity, ()) if include_history else ()

        def write():
            output = export(drive, snapshot, kind, history=rows, include_raw=include_raw)
            atomic_write_text(Path(destination), output, mode=0o600)
            return True

        def complete(result):
            if result:
                self._test_feedback = self._tr("Disk raporu kaydedildi.", "Drive report saved.")
        self._run(write, complete)

    def _open_deep_diagnostics_dialog(self) -> None:
        drive = self._selected_drive()
        if drive is None:
            return
        snapshot = self.snapshots.get(drive.identity)
        options = supported_diagnostic_options(drive, snapshot)
        dlg = Gtk.Dialog(
            title=self._tr(f"Derinlemesine Tanılama — {drive.model or drive.name}", f"Deep Diagnostics — {drive.model or drive.name}"),
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(580, 420)
        box = dlg.get_content_area()
        box.set_spacing(10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)

        if any(opt.get("backup_warning") for opt in options):
            box.pack_start(
                inline_banner(
                    self._tr(
                        "Bu sürücüde kritik sağlık uyarısı tespit edildi. Yoğun donanım testleri öncesinde verilerinizi yedeklemeniz önerilir.",
                        "Critical health indicators were detected on this drive. Back up your data before running intensive hardware tests.",
                    ),
                    role="warning",
                    language=self.window.preferences.language,
                ),
                False,
                False,
                0,
            )

        for opt in options:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.get_style_context().add_class("ds-surface")
            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            info.set_hexpand(True)
            title = Gtk.Label(label=self._tr(opt["title_tr"], opt["title_en"]), xalign=0)
            title.get_style_context().add_class("ds-card-title")
            desc = Gtk.Label(label=self._tr(opt["desc_tr"], opt["desc_en"]), xalign=0, wrap=True)
            desc.get_style_context().add_class("ds-secondary-text")
            dur = (
                self._tr(f"~{opt['duration_min']} dk", f"~{opt['duration_min']} min")
                if opt["duration_min"]
                else self._tr("Anlık / cihaz bağımlı", "Quick / device-dependent")
            )
            meta_parts = [
                self._tr("Destekleniyor", "Supported") if opt["supported"] else self._tr("Desteklenmiyor", "Unsupported"),
                dur,
                self._tr(opt["impact_tr"], opt["impact_en"]),
            ]
            if opt["auth_required"]:
                meta_parts.append(self._tr("Yönetici yetkisi gerekebilir", "May require admin auth"))
            meta = Gtk.Label(label=" · ".join(meta_parts), xalign=0, wrap=True)
            meta.get_style_context().add_class("ds-technical-text")
            for w in (title, desc, meta):
                info.pack_start(w, False, False, 0)
            card.pack_start(info, True, True, 0)

            start_btn = Gtk.Button(label=self._tr("Başlat", "Start"))
            start_btn.set_valign(Gtk.Align.CENTER)
            start_btn.set_sensitive(bool(opt["supported"]))
            if opt["id"] == "deep_report":
                start_btn.get_style_context().add_class("suggested-action")
            start_btn.connect("clicked", lambda _b, oid=opt["id"], d=dlg: self._on_deep_option_selected(d, drive, oid))
            card.pack_end(start_btn, False, False, 0)
            box.pack_start(card, False, False, 0)

        dlg.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _on_deep_option_selected(self, dialog: Gtk.Dialog, drive: PhysicalDevice, option_id: str) -> None:
        dialog.response(Gtk.ResponseType.CLOSE)
        if option_id == "deep_report":
            prev = self.snapshots.get(drive.identity)
            self._test_feedback = self._tr("Ayrıntılı sağlık raporu toplanıyor…", "Collecting detailed health report…")
            self._sync_state()

            def work():
                return run_deep_diagnostic(self.service, drive, previous=prev)

            def done(report: DeepDiagnosticReport):
                self._record(drive, report.snapshot)
                self._test_feedback = self._tr("Ayrıntılı sağlık raporu tamamlandı.", "Detailed health report completed.")
                self._show_deep_report_dialog(report)

            self._run(work, done)
        else:
            self._run_test(drive, option_id)

    def _show_deep_report_dialog(self, report: DeepDiagnosticReport) -> None:
        dlg = Gtk.Dialog(
            title=self._tr(f"Tanılama Raporu — {report.device_model}", f"Diagnostic Report — {report.device_model}"),
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(600, 440)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        lines = [
            f"{self._tr('Sürücü', 'Drive')}: {report.device_model} ({report.device_path})",
            f"{self._tr('Kontrolcü / Tür', 'Controller / Kind')}: {report.controller_info} · FW {report.firmware}",
            f"{self._tr('Genel Sonuç', 'Overall Status')}: {report.overall_status}",
            f"{self._tr('Başlangıç / Bitiş', 'Started / Finished')}: {report.started_at} → {report.finished_at}",
        ]
        if report.new_error_deltas:
            lines.append(f"{self._tr('Yeni Hata Artışları', 'New Error Deltas')}: {report.new_error_deltas}")
        if report.unsupported_checks:
            lines.append(f"{self._tr('Desteklenmeyen Kontroller', 'Unsupported Checks')}: {', '.join(report.unsupported_checks)}")
        if report.recommendations:
            lines.append(f"{self._tr('Öneriler', 'Recommendations')}: " + " ".join(report.recommendations))
        if report.error_logs:
            lines.append(f"{self._tr('Hata Günlükleri', 'Error Logs')}: " + "; ".join(report.error_logs))
        tv = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        tv.get_buffer().set_text("\n\n".join(lines))
        sc = Gtk.ScrolledWindow()
        sc.set_vexpand(True)
        sc.add(tv)
        box.pack_start(sc, True, True, 0)
        dlg.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dlg.show_all()
        dlg.run()
        dlg.destroy()
