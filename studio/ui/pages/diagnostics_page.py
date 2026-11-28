"""Diagnostics & User Journal Logs page (Faz 3)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, page_header

from studio.core.app_inventory import detect_broken_desktop_entries
from studio.core.atomic_io import atomic_write_text
from studio.startup.diagnostics import DiagnosticItem, collect_diagnostics
from studio.startup.journal_reader import export_journal_text, query_user_journal
from studio.startup.xdg_autostart import detect_duplicate_autostart_entries


class DiagnosticsPageController:
    """Manages the Diagnostics & Journalctl Logs page."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.diagnostics: list[DiagnosticItem] = []
        self.journal_text: str = ""
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.scan_btn = Gtk.Button(label=self._tr("Taramayı Yenile", "Rescan"))
        self.scan_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.scan_btn, False, False, 0)

        self.header = page_header(
            self._tr("Tanılama ve Günlükler", "Diagnostics & Logs"),
            self._tr(
                "Bozuk başlangıç girdileri, başarısız servisler ve maskelenmiş kullanıcı günlükleri.",
                "Broken startup entries, failed services, and redacted user logs.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.sub_notebook = Gtk.Notebook()
        self.sub_notebook.set_vexpand(True)
        self.container.pack_start(self.sub_notebook, True, True, 0)

        # Tab 1: Diagnostics
        diag_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        diag_box.set_margin_top(10)
        self.diag_stack = Gtk.Stack()
        diag_box.pack_start(self.diag_stack, True, True, 0)

        diag_scroller = Gtk.ScrolledWindow()
        diag_scroller.set_min_content_height(260)
        self.diag_list = Gtk.ListBox()
        self.diag_list.get_style_context().add_class("kit-list-card")
        self.diag_list.set_selection_mode(Gtk.SelectionMode.NONE)
        diag_scroller.add(self.diag_list)
        self.diag_stack.add_named(diag_scroller, "list")

        self.diag_empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.diag_stack.add_named(self.diag_empty, "empty")
        self.sub_notebook.append_page(diag_box, Gtk.Label(label=self._tr("Tanılama", "Diagnostics")))

        # Tab 2: Journalctl Logs
        log_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        log_box.set_margin_top(10)
        from studio.ui.components import responsive_flowbox

        log_bar = responsive_flowbox(spacing=8, max_per_line=6)
        self.boot_combo = Gtk.ComboBoxText()
        self.boot_combo.append("0", self._tr("Mevcut Açılış", "Current Boot"))
        self.boot_combo.append("-1", self._tr("Önceki Açılış", "Previous Boot"))
        self.boot_combo.set_active_id("0")
        log_bar.add(self.boot_combo)

        self.prio_combo = Gtk.ComboBoxText()
        self.prio_combo.append("", self._tr("Tüm Seviyeler", "All Levels"))
        self.prio_combo.append("err", "err")
        self.prio_combo.append("warning", "warning")
        self.prio_combo.append("info", "info")
        self.prio_combo.set_active_id("")
        log_bar.add(self.prio_combo)

        self.log_search = Gtk.SearchEntry()
        self.log_search.set_width_chars(18)
        self.log_search.set_placeholder_text(self._tr("Günlük metninde ara...", "Search logs..."))
        log_bar.add(self.log_search)

        self.log_query_btn = Gtk.Button(label=self._tr("Sorgula", "Query"))
        self.log_query_btn.connect("clicked", lambda _b: self.load_logs_async())
        log_bar.add(self.log_query_btn)

        self.log_copy_btn = Gtk.Button(label=self._tr("Kopyala", "Copy"))
        self.log_copy_btn.connect("clicked", self._on_copy_logs)
        log_bar.add(self.log_copy_btn)

        self.log_export_btn = Gtk.Button(label=self._tr("Dışa Aktar", "Export"))
        self.log_export_btn.connect("clicked", self._on_export_logs)
        log_bar.add(self.log_export_btn)

        log_box.pack_start(log_bar, False, False, 0)

        log_scroller = Gtk.ScrolledWindow()
        log_scroller.set_min_content_height(260)
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_monospace(True)
        log_scroller.add(self.log_view)
        log_box.pack_start(log_scroller, True, True, 0)

        self.sub_notebook.append_page(log_box, Gtk.Label(label=self._tr("Günlükler (journalctl)", "Logs (journalctl)")))

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Tanılama ve Günlükler", "Diagnostics & Logs"),
            self._tr(
                "Bozuk başlangıç girdileri, başarısız servisler ve maskelenmiş kullanıcı günlükleri.",
                "Broken startup entries, failed services, and redacted user logs.",
            ),
        )
        self.scan_btn.set_label(self._tr("Taramayı Yenile", "Rescan"))

    def reload_async(self) -> None:
        def worker() -> None:
            auto_entries = list(getattr(self.window.startup_page, "entries", []))
            dups = detect_duplicate_autostart_entries(auto_entries)
            units = list(getattr(self.window.services_page, "user_units", []))
            broken = detect_broken_desktop_entries()
            items = collect_diagnostics(
                autostart_entries=auto_entries,
                duplicate_groups=dups,
                systemd_units=units,
                desktop_issues=broken,
                watcher_lock_busy=False,
            )
            GLib.idle_add(self._on_diag_loaded, items)

        threading.Thread(target=worker, daemon=True).start()

    def _on_diag_loaded(self, items: list[DiagnosticItem]) -> bool:
        self.diagnostics = items
        for child in self.diag_list.get_children():
            self.diag_list.remove(child)
        if not items:
            for child in self.diag_empty.get_children():
                self.diag_empty.remove(child)
            self.diag_empty.pack_start(
                empty_state(
                    self._tr("Sorun tespit edilmedi", "No issues detected"),
                    self._tr(
                        "Başlangıç girdileri, servisler ve masaüstü dosyaları sağlıklı görünüyor.",
                        "Startup entries, services, and desktop files look healthy.",
                    ),
                    icon_name="emblem-default-symbolic",
                ),
                True,
                True,
                0,
            )
            self.diag_empty.show_all()
            self.diag_stack.set_visible_child_name("empty")
        else:
            conf_map = {
                "high": self._tr("Yüksek Önem", "High"),
                "medium": self._tr("Orta Önem", "Medium"),
                "low": self._tr("Düşük / Bilgi", "Info"),
            }
            cat_map = {
                "missing_executable": self._tr("Eksik Çalıştırılabilir Dosya", "Missing Executable"),
                "broken_symlink": self._tr("Bozuk Sembolik Bağlantı", "Broken Symlink"),
                "invalid_working_dir": self._tr("Geçersiz Çalışma Dizini", "Invalid Working Dir"),
                "incompatible_condition": self._tr("Masaüstü Koşulu (Bilgi)", "Desktop Condition (Info)"),
                "duplicate_autostart": self._tr("Olası Yinelenen Girdi", "Probable Duplicate"),
                "failed_service": self._tr("Başarısız Servis", "Failed Service"),
                "watcher_conflict": self._tr("İzleyici Kilidi Çakışması", "Watcher Conflict"),
            }
            for item in items:
                row = Gtk.ListBoxRow()
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                box.set_margin_top(6)
                box.set_margin_bottom(6)
                box.set_margin_start(8)
                box.set_margin_end(8)
                sev_lbl = conf_map.get(item.confidence, item.confidence)
                cat_lbl = cat_map.get(item.category, item.category)
                title = Gtk.Label(label=f"[{sev_lbl}] {item.title} — {cat_lbl}", xalign=0)
                title.set_line_wrap(True)
                box.pack_start(title, False, False, 0)
                fix_lbl = Gtk.Label(label=f"→ {item.suggested_fix}", xalign=0)
                fix_lbl.set_line_wrap(True)
                fix_lbl.get_style_context().add_class("dim-label")
                box.pack_start(fix_lbl, False, False, 0)
                exp = Gtk.Expander(label=self._tr("Teknik Ayrıntılar", "Technical Details"))
                det = Gtk.Label(label=f"{item.source}\n{item.detail}", xalign=0)
                det.set_line_wrap(True)
                det.get_style_context().add_class("dim-label")
                exp.add(det)
                box.pack_start(exp, False, False, 0)
                row.add(box)
                self.diag_list.add(row)
            self.diag_list.show_all()
            self.diag_stack.set_visible_child_name("list")

        if hasattr(self.window, "refresh_overview_metrics"):
            self.window.refresh_overview_metrics()
        return False

    def load_logs_async(self) -> None:
        boot = int(self.boot_combo.get_active_id() or "0")
        prio = self.prio_combo.get_active_id() or ""
        needle = self.log_search.get_text().strip()

        def worker() -> None:
            recs = query_user_journal(boot_offset=boot, priority=prio, limit=200, search=needle)
            text = export_journal_text(recs)
            GLib.idle_add(self._on_logs_loaded, text)

        threading.Thread(target=worker, daemon=True).start()

    def _on_logs_loaded(self, text: str) -> bool:
        self.journal_text = text
        display = text or self._tr("Kayıt bulunamadı.", "No log entries found.")
        self.log_view.get_buffer().set_text(display)
        return False

    def _on_copy_logs(self, _btn: Gtk.Button) -> None:
        if not self.journal_text:
            return
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(self.journal_text, -1)

    def _on_export_logs(self, _btn: Gtk.Button) -> None:
        from pathlib import Path

        dialog = Gtk.FileChooserDialog(
            title=self._tr("Günlükleri Dışa Aktar", "Export Logs"),
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        dialog.set_current_name("zorin-studio-user-logs.txt")
        if dialog.run() == Gtk.ResponseType.OK:
            target = dialog.get_filename()
            if target:
                atomic_write_text(Path(target), self.journal_text, mode=0o600)
        dialog.destroy()
