"""System & Hardware Information page controller (Section 5)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import info_row, inline_banner, page_header

from studio.system_info.collector import collect_system_snapshot
from studio.system_info.exporter import export_system_report
from studio.system_info.models import SystemSnapshot
from studio.ui.components import metric_card, responsive_flowbox


def _fmt_gib(num_bytes: int) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GiB"


class SystemInformationPageController:
    """GTK3 controller for read-only System & Hardware Information and anonymized reports."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.snapshot: SystemSnapshot | None = None
        self._has_loaded = False
        self._busy = False
        self._destroyed = False
        self._build_ui()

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

        self.report_btn = Gtk.Button(label=self._tr("Rapor Önizle / Dışa Aktar", "Preview / Export Report"))
        self.report_btn.get_style_context().add_class("suggested-action")
        self.report_btn.connect("clicked", lambda _b: self._open_report_dialog())
        actions.pack_start(self.report_btn, False, False, 0)

        self.header = page_header(
            self._tr("Sistem ve Donanım Bilgileri", "System & Hardware Information"),
            self._tr(
                "İşletim sistemi, işlemci, bellek, GPU, depolama ve batarya durumunu inceleyin.",
                "Inspect operating system, CPU, memory, GPU, storage, and battery status.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_slot, False, False, 0)

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.container.pack_start(self.content_box, True, True, 0)

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def reload_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.set_sensitive(False)

        def worker() -> None:
            snap = collect_system_snapshot()
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, snap)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, snap: SystemSnapshot) -> bool:
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.snapshot = snap
        self._render()
        return False

    def _section_card(self, title: str) -> tuple[Gtk.Box, Gtk.Box]:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("kit-card")
        lbl = Gtk.Label(label=title, xalign=0)
        lbl.get_style_context().add_class("kit-card-title")
        card.pack_start(lbl, False, False, 0)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.pack_start(body, False, False, 0)
        return card, body

    def _render(self) -> None:
        self._clear_box(self.content_box)
        snap = self.snapshot
        if snap is None:
            return

        unknown = self._tr("Bilinmiyor", "Unknown")
        unsupported = self._tr("Desteklenmiyor", "Unsupported")

        # Top summary cards
        flow = responsive_flowbox(spacing=10, max_per_line=4)
        flow.add(metric_card(self._tr("İşletim Sistemi", "OS"), snap.general.distro, icon_name="computer-symbolic"))
        flow.add(metric_card(self._tr("İşlemci", "CPU"), f"{snap.cpu.physical_cores}C / {snap.cpu.logical_cores}T", icon_name="cpu-symbolic"))
        ram_val = f"{_fmt_gib(snap.memory.used_bytes)} / {_fmt_gib(snap.memory.total_bytes)}"
        flow.add(metric_card(self._tr("Bellek", "Memory"), ram_val, icon_name="drive-harddisk-symbolic"))
        bat_val = f"{snap.battery.percentage:.0f}%" if snap.battery.present and snap.battery.percentage is not None else self._tr("AC / Yok", "AC / None")
        flow.add(metric_card(self._tr("Batarya", "Battery"), bat_val, icon_name="battery-good-symbolic"))
        self.content_box.pack_start(flow, False, False, 0)

        # General & Session
        gen_card, gen_body = self._section_card(self._tr("Genel Sistem ve Oturum", "General System & Session"))
        gen_body.pack_start(info_row(self._tr("Dağıtım", "Distro"), f"{snap.general.distro} {snap.general.distro_version}".strip()), False, False, 0)
        gen_body.pack_start(info_row("Kernel", f"{snap.general.kernel} ({snap.general.arch})"), False, False, 0)
        gen_body.pack_start(info_row(self._tr("Masaüstü / Oturum", "Desktop / Session"), f"{snap.general.desktop_env} • GNOME {snap.general.gnome_shell_version or unknown} • {snap.general.session_type}"), False, False, 0)
        gen_body.pack_start(info_row("Python / GTK", f"Python {snap.general.python_version} • GTK {snap.general.gtk_version or unknown}"), False, False, 0)
        self.content_box.pack_start(gen_card, False, False, 0)

        # CPU & Memory
        cpu_card, cpu_body = self._section_card(self._tr("İşlemci ve Bellek", "Processor & Memory"))
        cpu_body.pack_start(info_row(self._tr("Model", "Model"), snap.cpu.model), False, False, 0)
        cpu_body.pack_start(info_row(self._tr("Frekans / Sıcaklık", "Frequency / Temp"), f"{snap.cpu.freq_mhz:.0f} MHz" if snap.cpu.freq_mhz else unsupported, ), False, False, 0)
        if snap.cpu.temperature_c is not None:
            cpu_body.pack_start(info_row(self._tr("CPU Sıcaklığı", "CPU Temperature"), f"{snap.cpu.temperature_c:.1f} °C"), False, False, 0)
        cpu_body.pack_start(info_row("RAM", f"{_fmt_gib(snap.memory.used_bytes)} / {_fmt_gib(snap.memory.total_bytes)} (Avail: {_fmt_gib(snap.memory.available_bytes)})"), False, False, 0)
        cpu_body.pack_start(info_row("Swap / zram", f"{_fmt_gib(snap.memory.swap_used_bytes)} / {_fmt_gib(snap.memory.swap_total_bytes)} • zram: {', '.join(snap.memory.zram_devices) or self._tr('Yok', 'None')}"), False, False, 0)
        self.content_box.pack_start(cpu_card, False, False, 0)

        # GPUs
        gpu_card, gpu_body = self._section_card(self._tr("Grafik İşlemcileri (GPU)", "Graphics (GPU)"))
        if not snap.gpus:
            gpu_body.pack_start(info_row("GPU", unknown), False, False, 0)
        else:
            for idx, gpu in enumerate(snap.gpus, start=1):
                details = [gpu.vendor]
                if gpu.driver:
                    details.append(f"{gpu.driver} {gpu.driver_version}".strip())
                if gpu.vram_mb is not None:
                    details.append(f"{gpu.vram_mb} MiB VRAM")
                if gpu.temperature_c is not None:
                    details.append(f"{gpu.temperature_c:.0f} °C")
                gpu_body.pack_start(info_row(f"GPU {idx}: {gpu.name}", " • ".join(details)), False, False, 0)
        self.content_box.pack_start(gpu_card, False, False, 0)

        # Storage
        st_card, st_body = self._section_card(self._tr("Depolama (Salt Okunur)", "Storage (Read-Only)"))
        if not snap.storage:
            st_body.pack_start(info_row(self._tr("Diskler", "Mounts"), unknown), False, False, 0)
        else:
            for m in snap.storage:
                st_body.pack_start(
                    info_row(f"{m.mount_point} ({m.fstype})", f"{_fmt_gib(m.used_bytes)} / {_fmt_gib(m.total_bytes)} ({_fmt_gib(m.free_bytes)} free)"),
                    False,
                    False,
                    0,
                )
        self.content_box.pack_start(st_card, False, False, 0)

        # Battery link
        bat_card, bat_body = self._section_card(self._tr("Batarya ve Güç", "Battery & Power"))
        bat_body.pack_start(
            info_row(self._tr("Durum", "Status"), f"{bat_val} • {snap.battery.status}"),
            False,
            False,
            0,
        )
        if snap.battery.health_pct is not None:
            bat_body.pack_start(info_row(self._tr("Batarya Sağlığı", "Battery Health"), f"{snap.battery.health_pct:.1f}%"), False, False, 0)
        power_link = Gtk.Button(label=self._tr("Güç Yönetimine Git", "Open Power Management"))
        power_link.set_halign(Gtk.Align.START)
        power_link.connect("clicked", lambda _b: self.window._navigate_to("power"))
        bat_body.pack_start(power_link, False, False, 0)
        self.content_box.pack_start(bat_card, False, False, 0)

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
        for key, lbl in (("text", "Text"), ("markdown", "Markdown"), ("json", "JSON")):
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
                    Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                    Gtk.STOCK_SAVE, Gtk.ResponseType.ACCEPT,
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
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.report_btn.set_label(self._tr("Rapor Önizle / Dışa Aktar", "Preview / Export Report"))
        self.header.set_texts(
            self._tr("Sistem ve Donanım Bilgileri", "System & Hardware Information"),
            self._tr(
                "İşletim sistemi, işlemci, bellek, GPU, depolama ve batarya durumunu inceleyin.",
                "Inspect operating system, CPU, memory, GPU, storage, and battery status.",
            ),
        )
        if self._has_loaded:
            self._render()
