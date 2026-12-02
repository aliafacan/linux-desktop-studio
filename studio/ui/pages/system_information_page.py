"""System & Hardware Information page controller (Section 5)."""

from __future__ import annotations

import re
import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # type: ignore

from studio.system_info.collector import collect_system_snapshot
from studio.system_info.exporter import export_system_report
from studio.system_info.models import SystemSnapshot
from studio.system_info.presentation import desktop_name, device_model, session_name
from studio.ui.components import information_row, section_title, settings_group
from studio.ui.presentation import HardwareCard, SectionGroup, StudioPageHeader, content_width_tier, format_decimal


def _fmt_gib(num_bytes: int, language: str = "en") -> str:
    return f"{format_decimal(num_bytes / (1024 ** 3), 2, language)} GiB"


def _clean_hw_name(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\((?:R|TM)\)", "", raw or "")).strip()


class SystemInformationPageController:
    """GTK3 controller for read-only System & Hardware Information and anonymized reports."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.snapshot: SystemSnapshot | None = None
        self._has_loaded = False
        self._busy = False
        self._destroyed = False
        self._hw_cards: list[HardwareCard] = []
        self._device_grid: Gtk.Grid | None = None
        self._device_cols: int = 0
        self._build_ui()
        self.container.connect("size-allocate", self._on_container_allocate)

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def cleanup(self) -> None:
        self._destroyed = True

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.report_btn = Gtk.Button(label=self._tr("Sistem Raporu", "System Report"))
        self.report_btn.get_style_context().add_class("suggested-action")
        self.report_btn.connect("clicked", lambda _b: self._open_report_dialog())
        self.report_btn.set_sensitive(False)
        actions.pack_start(self.report_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Sistem Bilgileri", "System Information"),
            self._tr(
                "İşletim sistemi, işlemci, bellek, GPU, depolama ve batarya durumunu inceleyin.",
                "Inspect operating system, CPU, memory, GPU, storage, and battery status.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_style_context().add_class("dim-label")
        self.status.set_no_show_all(True)
        self.container.pack_start(self.status, False, False, 0)
        self._show_status()

        # Keep the most useful facts visible above the long technical report.
        # These cards are deliberately populated only after the read-only
        # collector returns; a placeholder never implies a zero value.
        self.summary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.summary_row.set_homogeneous(True)
        self.summary_cards: dict[str, tuple[Gtk.Label, Gtk.Label]] = {}
        for key, label in (
            ("os", self._tr("İşletim sistemi", "Operating system")),
            ("cpu", "CPU"),
            ("memory", self._tr("Bellek", "Memory")),
            ("battery", self._tr("Batarya", "Battery")),
        ):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("ds-surface")
            card.set_margin_bottom(4)
            caption = Gtk.Label(label=label, xalign=0)
            caption.get_style_context().add_class("dim-label")
            value = Gtk.Label(label="—", xalign=0)
            value.get_style_context().add_class("ds-card-title")
            value.set_ellipsize(3)  # Pango.EllipsizeMode.END without another import
            card.pack_start(caption, False, False, 0)
            card.pack_start(value, False, False, 0)
            self.summary_row.pack_start(card, True, True, 0)
            self.summary_cards[key] = caption, value
        # The hardware cards below are the authoritative visual summary.  Keep
        # the legacy value cache for compatibility, but do not render a second
        # row that repeats CPU, memory and battery information.
        self.summary_row.set_no_show_all(True)
        self.summary_row.hide()

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.container.pack_start(self.content_box, True, True, 0)

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def _on_container_allocate(self, _widget: Gtk.Widget, allocation: Gdk.Rectangle) -> None:
        if allocation is not None and allocation.width > 0:
            self._relayout_device_grid(allocation.width)

    def _relayout_device_grid(self, width: int) -> None:
        if self._device_grid is None or not self._hw_cards:
            return
        tier = content_width_tier(width)
        cols = 2 if tier in ("wide", "medium") or width <= 1 else 1
        if cols == self._device_cols:
            return
        self._device_cols = cols
        for child in list(self._device_grid.get_children()):
            self._device_grid.remove(child)
        for idx, card in enumerate(self._hw_cards):
            card.set_hexpand(True)
            card.set_vexpand(False)
            row, col = divmod(idx, cols)
            self._device_grid.attach(card, col, row, 1, 1)
        self._device_grid.show_all()

    def reload_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.set_sensitive(False)
        self._show_status()

        def worker() -> None:
            try:
                snapshot = collect_system_snapshot()
            except (OSError, ValueError):
                snapshot = None
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, snapshot)

        threading.Thread(target=worker, daemon=True).start()

    def _show_status(self) -> None:
        if self._busy or not self._has_loaded:
            message = self._tr("Sistem bilgileri yükleniyor…", "Loading system information…")
        elif self.snapshot is None:
            message = self._tr("Sistem bilgileri alınamadı. Yeniden deneyin.", "Could not read system information. Try refreshing.")
        else:
            message = ""
        self.status.set_text(message)
        self.status.set_visible(bool(message))

    def _on_loaded(self, snap: SystemSnapshot | None) -> bool:
        if self._destroyed:
            return False
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.report_btn.set_sensitive(snap is not None)
        self.snapshot = snap
        self._show_status()
        self._render()
        return False

    def _group(self, title: str, rows: list[tuple[str, str]]) -> Gtk.Box:
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        section.pack_start(section_title(title), False, False, 0)
        group = settings_group()
        for name, value in rows:
            group.pack_start(information_row(name, value), False, False, 0)
        section.pack_start(group, False, False, 0)
        self.content_box.pack_start(section, False, False, 0)
        return section

    def _usage_row(self, title: str, used: int, total: int) -> Gtk.Box:
        lang = self._lang()
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        pct = min(100.0, max(0.0, (used / total) * 100.0)) if total > 0 else 0.0
        row.pack_start(
            information_row(title, f"{_fmt_gib(used, lang)} / {_fmt_gib(total, lang)} ({format_decimal(pct, 0, lang)}%)"),
            False,
            False,
            0,
        )
        progress = Gtk.ProgressBar(fraction=min(1.0, max(0.0, used / total)))
        progress.get_accessible().set_name(title)
        progress.set_margin_start(12)
        progress.set_margin_end(12)
        progress.set_margin_bottom(10)
        row.pack_start(progress, False, False, 0)
        return row

    def _render(self) -> None:
        self._clear_box(self.content_box)
        snap = self.snapshot
        if snap is None:
            return

        tr = self._tr
        lang = self._lang()
        unknown = tr("Bilinmiyor", "Unknown")
        unavailable = tr("Kullanılamıyor", "Not available")
        general = snap.general
        cpu = snap.cpu
        memory = snap.memory
        self.summary_cards["os"][1].set_text(general.distro or unknown)
        self.summary_cards["cpu"][1].set_text(
            f"{cpu.physical_cores}C / {cpu.logical_cores}T" if cpu.logical_cores else unknown
        )
        self.summary_cards["memory"][1].set_text(
            f"{_fmt_gib(memory.used_bytes, lang)} / {_fmt_gib(memory.total_bytes, lang)}"
            if memory.total_bytes else unavailable
        )
        battery = snap.battery
        self.summary_cards["battery"][1].set_text(
            f"{battery.percentage:.0f}%" if battery.present and battery.percentage is not None
            else (self._tr("Algılanmadı", "Not detected") if not battery.present else unavailable)
        )
        identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        identity.get_style_context().add_class("ds-surface")
        identity.set_margin_bottom(2)
        icon = Gtk.Image.new_from_icon_name("computer-symbolic", Gtk.IconSize.DND)
        icon.set_pixel_size(28)
        identity.pack_start(icon, False, False, 0)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels.pack_start(section_title(device_model() or general.distro or unknown), False, False, 0)
        desktop = desktop_name(general.desktop_env) or unknown
        session = session_name(general.session_type) or unknown
        label = Gtk.Label(label=" · ".join(filter(None, (general.distro, desktop, session))), xalign=0, wrap=True)
        label.get_style_context().add_class("dim-label")
        labels.pack_start(label, False, False, 0)
        identity.pack_start(labels, True, True, 0)
        self.content_box.pack_start(identity, False, False, 0)

        battery_status = {
            "charging": tr("Şarj oluyor", "Charging"),
            "discharging": tr("Pille çalışıyor", "Discharging"),
            "full": tr("Dolu", "Full"),
            "not charging": tr("Şarj olmuyor", "Not charging"),
        }.get(battery.status.lower(), unknown)
        if not battery.present:
            battery_status = tr("Batarya algılanmadı", "No battery detected")

        device_grid = Gtk.Grid(column_spacing=12, row_spacing=12)
        device_grid.set_column_homogeneous(True)
        device_grid.set_hexpand(True)

        cpu_card = HardwareCard(
            tr("İşlemci", "Processor"),
            "cpu-symbolic",
            _clean_hw_name(cpu.model) or unknown,
        )
        cpu_card.add_fact(tr("Çekirdek", "Cores"), str(cpu.physical_cores))
        cpu_card.add_fact(tr("İş parçacığı", "Threads"), str(cpu.logical_cores))
        if cpu.freq_mhz is not None:
            cpu_card.add_fact(tr("Frekans", "Frequency"), f"{cpu.freq_mhz:.0f} MHz")
        if cpu.temperature_c is not None:
            cpu_card.add_fact(tr("Sıcaklık", "Temperature"), f"{format_decimal(cpu.temperature_c, 1, lang)} °C")

        memory_card = HardwareCard(
            tr("Bellek", "Memory"),
            "memory-symbolic",
            _fmt_gib(memory.total_bytes, lang) if memory.total_bytes else unavailable,
        )
        memory_card.primary_label.get_style_context().remove_class("ds-hardware-value")
        memory_card.primary_label.get_style_context().add_class("ds-metric-value")
        if memory.total_bytes:
            memory_card.add_fact(tr("Kullanılan", "Used"), _fmt_gib(memory.used_bytes, lang))
            memory_card.add_fact(tr("Kullanılabilir", "Available"), _fmt_gib(memory.available_bytes, lang))
            mem_bar = Gtk.ProgressBar(fraction=min(1.0, max(0.0, memory.used_bytes / memory.total_bytes)))
            memory_card.pack_start(mem_bar, False, False, 0)
        swap_text = (
            f"{_fmt_gib(memory.swap_used_bytes, lang)} / {_fmt_gib(memory.swap_total_bytes, lang)}"
            if memory.swap_total_bytes
            else unavailable
        )
        memory_card.add_fact(tr("Takas (Kullanılan / Toplam)", "Swap (Used / Total)"), swap_text)

        hw_cards: list[HardwareCard] = [cpu_card, memory_card]
        if not snap.gpus:
            gpu_card = HardwareCard(tr("Grafik", "Graphics"), "video-display-symbolic", unavailable)
            gpu_card.add_fact(tr("Durum", "Status"), unavailable)
            hw_cards.append(gpu_card)
        else:
            for idx, gpu in enumerate(snap.gpus, start=1):
                g_title = tr("Grafik", "Graphics") if len(snap.gpus) == 1 else f"{tr('Grafik', 'Graphics')} {idx}"
                gpu_card = HardwareCard(g_title, "video-display-symbolic", _clean_hw_name(gpu.name), gpu.vendor or "")
                if gpu.driver:
                    gpu_card.add_fact(tr("Sürücü", "Driver"), f"{gpu.driver} {gpu.driver_version}".strip())
                if gpu.vram_mb is not None:
                    vram_str = f"{format_decimal(gpu.vram_mb / 1024.0, 1, lang)} GiB" if gpu.vram_mb >= 1024 else f"{gpu.vram_mb} MiB"
                    gpu_card.add_fact("VRAM", vram_str)
                if gpu.temperature_c is not None:
                    gpu_card.add_fact(tr("Sıcaklık", "Temperature"), f"{format_decimal(gpu.temperature_c, 0, lang)} °C")
                hw_cards.append(gpu_card)

        battery_primary = f"{battery.percentage:.0f}%" if battery.present and battery.percentage is not None else battery_status
        battery_sub = battery_status if (battery.present and battery.percentage is not None) else ""
        battery_card = HardwareCard(
            tr("Batarya ve Güç", "Battery & Power"),
            "battery-symbolic",
            battery_primary,
            battery_sub,
        )
        if battery.present and battery.percentage is not None:
            battery_card.primary_label.get_style_context().remove_class("ds-hardware-value")
            battery_card.primary_label.get_style_context().add_class("ds-metric-value")
        if battery.ac_online is not None:
            battery_card.add_fact(tr("Güç kaynağı", "Power source"), tr("Adaptör", "AC Adapter") if battery.ac_online else tr("Batarya", "Battery"))
        if battery.health_pct is not None:
            battery_card.add_fact(tr("Sağlık", "Health"), f"{format_decimal(battery.health_pct, 1, lang)}%")
        if battery.power_profile:
            battery_card.add_fact(tr("Güç profili", "Power profile"), battery.power_profile)
        power_link = Gtk.Button(label=tr("Güç Yönetimi", "Power Management"), halign=Gtk.Align.START)
        power_link.connect("clicked", lambda _button: self.window._navigate_to("power"))
        battery_card.pack_end(power_link, False, False, 0)
        hw_cards.append(battery_card)

        self._hw_cards = hw_cards
        self._device_grid = device_grid
        self._device_cols = 0
        self._relayout_device_grid(self.container.get_allocated_width())
        self.content_box.pack_start(SectionGroup(tr("Donanım", "Hardware")), False, False, 0)
        self.content_box.pack_start(device_grid, False, False, 0)

        storage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        storage_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        storage_head.pack_start(section_title(tr("Depolama", "Storage")), True, True, 0)
        health_link = Gtk.Button(label=tr("Disk sağlığını görüntüle", "View disk health"))
        health_link.connect("clicked", lambda _button: self.window._navigate_to("disk_health"))
        storage_head.pack_end(health_link, False, False, 0)
        storage.pack_start(storage_head, False, False, 0)
        if snap.storage:
            volumes = settings_group()
            for mount in snap.storage:
                label = f"{mount.mount_point} ({mount.fstype})"
                row = (self._usage_row(label, mount.used_bytes, mount.total_bytes)
                       if mount.total_bytes > 0 else information_row(label, unavailable))
                volumes.pack_start(row, False, False, 0)
            storage.pack_start(volumes, False, False, 0)
        else:
            volumes = settings_group()
            volumes.pack_start(information_row(tr("Diskler", "Drives"), unavailable), False, False, 0)
            storage.pack_start(volumes, False, False, 0)
        self.content_box.pack_start(storage, False, False, 0)

        details = Gtk.Expander(label=tr("Teknik ayrıntılar", "Technical details"))
        details.set_expanded(getattr(self, "details", None) is not None and self.details.get_expanded())
        technical = settings_group()
        for title, value in (
            (tr("İşlemci (Tam Ad)", "Processor (Full)"), cpu.model or unknown),
            (tr("Çekirdek", "Kernel"), f"{general.kernel} ({general.arch})"),
            ("GNOME Shell", general.gnome_shell_version or unavailable),
            ("Python / GTK", f"{general.python_version} / {general.gtk_version or unknown}"),
            (tr("Kullanılan / toplam takas alanı", "Swap used / total"), f"{_fmt_gib(memory.swap_used_bytes, lang)} / {_fmt_gib(memory.swap_total_bytes, lang)}"),
            ("zram", ", ".join(memory.zram_devices) or unavailable),
        ):
            technical.pack_start(information_row(title, value), False, False, 0)
        details.add(technical)
        self.details = details
        self.content_box.pack_start(details, False, False, 0)
        self.content_box.show_all()

    def _open_report_dialog(self) -> None:
        if self.snapshot is None:
            return
        dlg = Gtk.Dialog(
            title=self._tr("Anonimleştirilmiş Sistem Raporu", "Anonymized System Report"),
            transient_for=self.window,
            flags=0,
        )
        dlg.set_default_size(680, 480)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(12)
        box.set_margin_end(12)

        fmt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fmt_combo = Gtk.ComboBoxText()
        for key, lbl in (("text", self._tr("Düz metin", "Plain text")), ("markdown", "Markdown"), ("json", "JSON")):
            fmt_combo.append(key, lbl)
        fmt_combo.set_active_id("text")
        anon_chk = Gtk.CheckButton(label=self._tr("Kişisel bilgileri anonimleştir", "Anonymize personal data"))
        anon_chk.set_active(True)
        fmt_row.pack_start(fmt_combo, False, False, 0)
        fmt_row.pack_start(anon_chk, False, False, 0)
        box.pack_start(fmt_row, False, False, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        scroller.add(tv)
        box.pack_start(scroller, True, True, 0)

        def refresh_preview(*_args) -> None:
            assert self.snapshot is not None
            txt = export_system_report(
                self.snapshot,
                fmt=fmt_combo.get_active_id() or "text",
                anonymize=anon_chk.get_active(),
            )
            tv.get_buffer().set_text(txt)

        fmt_combo.connect("changed", refresh_preview)
        anon_chk.connect("toggled", refresh_preview)
        refresh_preview()

        copy_btn = dlg.add_button(self._tr("Panoya Kopyala", "Copy to Clipboard"), Gtk.ResponseType.APPLY)
        dlg.add_button(self._tr("Dışa Aktar", "Export File"), Gtk.ResponseType.OK)
        dlg.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)

        dlg.show_all()
        while True:
            resp = dlg.run()
            buf = tv.get_buffer()
            report_text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
            if resp == Gtk.ResponseType.APPLY:
                cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                cb.set_text(report_text, -1)
                copy_btn.set_label(self._tr("Kopyalandı", "Copied"))
                continue
            if resp == Gtk.ResponseType.OK:
                chooser = Gtk.FileChooserDialog(
                    title=self._tr("Sistem Raporunu Kaydet", "Save System Report"),
                    transient_for=dlg,
                    action=Gtk.FileChooserAction.SAVE,
                )
                chooser.add_buttons(
                    self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL,
                    self._tr("Kaydet", "Save"), Gtk.ResponseType.ACCEPT,
                )
                ext = {"json": "json", "markdown": "md"}.get(fmt_combo.get_active_id() or "text", "txt")
                chooser.set_current_name(f"zorin-system-report.{ext}")
                if chooser.run() == Gtk.ResponseType.ACCEPT:
                    fname = chooser.get_filename()
                    if fname:
                        with open(fname, "w", encoding="utf-8") as fh:
                            fh.write(report_text)
                chooser.destroy()
            break
        dlg.destroy()

    def refresh_texts(self) -> None:
        for key, label in (
            ("os", self._tr("İşletim sistemi", "Operating system")),
            ("cpu", "CPU"),
            ("memory", self._tr("Bellek", "Memory")),
            ("battery", self._tr("Batarya", "Battery")),
        ):
            self.summary_cards[key][0].set_text(label)
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.report_btn.set_label(self._tr("Sistem Raporu", "System Report"))
        self.header.set_texts(
            self._tr("Sistem Bilgileri", "System Information"),
            self._tr(
                "İşletim sistemi, işlemci, bellek, GPU, depolama ve batarya durumunu inceleyin.",
                "Inspect operating system, CPU, memory, GPU, storage, and battery status.",
            ),
        )
        self._show_status()
        if self._has_loaded:
            self._render()
