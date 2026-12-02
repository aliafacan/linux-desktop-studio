"""Redesigned Diagnostics & User Journal Logs page (Faz 6.3)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

from pathlib import Path
import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state

from studio.core.app_inventory import detect_broken_desktop_entries, desktop_id_for_app
from studio.core.atomic_io import atomic_write_text
from studio.startup.diagnostics import DiagnosticItem, collect_diagnostics
from studio.startup.journal_reader import export_journal_text, query_user_journal
from studio.startup.xdg_autostart import detect_duplicate_autostart_entries
from studio.ui.components import responsive_flowbox, status_badge


def classify_diagnostic(item: DiagnosticItem) -> tuple[str, str]:
    """Return (severity: 'error'|'warning'|'info', module: 'startup'|'services'|'apps'|'desktop')."""
    cat = item.category
    if cat in {"failed_service"}:
        return "error", "services"
    if cat in {"broken_symlink", "missing_executable"}:
        return "error", "startup"
    if cat in {"broken_desktop"}:
        return "error", "apps"
    if cat in {"invalid_working_dir", "duplicate_autostart"}:
        return "warning", "startup"
    if cat in {"watcher_conflict"}:
        return "warning", "desktop"
    if cat in {"incompatible_condition"}:
        return "info", "startup"
    if item.confidence == "high":
        return "error", "startup"
    if item.confidence == "medium":
        return "warning", "startup"
    return "info", "startup"


class DiagnosticsPageController:
    """Manages the Diagnostics & Journalctl Logs page."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.diagnostics: list[DiagnosticItem] = []
        self.journal_text: str = ""
        self.severity_filter = "all"
        self.module_filter = "all"
        self._has_loaded = False
        self._loading = False
        self._destroyed = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        self.scan_btn = Gtk.Button(label=self._tr("Taramayı Yenile", "Rescan"))
        self.scan_btn.get_style_context().add_class("kit-secondary-action")
        self.scan_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.scan_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Tanılama ve Günlükler", "Diagnostics & Logs"),
            self._tr(
                "Başlangıç, servis ve masaüstü sorunlarını yapılandırılmış olarak inceleyin; kullanıcı günlüklerini sorgulayın.",
                "Inspect structured startup, service, and desktop diagnostics, and query redacted user logs.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_style_context().add_class("dim-label")
        self.container.pack_start(self.status, False, False, 0)

        self.disk_health_link = Gtk.Button(halign=Gtk.Align.START)
        self.disk_health_link.set_no_show_all(True)
        self.disk_health_link.connect("clicked", lambda _button: self.window._navigate_to("disk_health"))
        self.container.pack_start(self.disk_health_link, False, False, 0)


        self.sub_notebook = Gtk.Notebook(scrollable=True)
        self.sub_notebook.set_vexpand(True)
        self.container.pack_start(self.sub_notebook, True, True, 0)

        # Tab 1: Diagnostics
        diag_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        diag_box.set_margin_top(10)

        self.summary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.summary_row.set_homogeneous(True)
        diag_box.pack_start(self.summary_row, False, False, 0)
        self._render_summary()

        filter_bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        chip_flow = responsive_flowbox(spacing=6, max_per_line=5)
        self.sev_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, tr_l, en_l in (
            ("all", "Tümü", "All"),
            ("error", "Hata", "Error"),
            ("warning", "Uyarı", "Warning"),
            ("info", "Bilgi", "Info"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_l, en_l))
            btn.get_style_context().add_class("filter-chip")
            if key == "all":
                btn.set_active(True)
            btn.connect("toggled", self._on_sev_toggled, key)
            chip_flow.add(btn)
            self.sev_buttons[key] = btn
        filter_bar.pack_start(chip_flow, True, True, 0)

        self.module_combo = Gtk.ComboBoxText()
        self.module_combo.append("all", self._tr("Tüm Modüller", "All Modules"))
        self.module_combo.append("startup", self._tr("Başlangıç", "Startup"))
        self.module_combo.append("services", self._tr("Servisler", "Services"))
        self.module_combo.append("apps", self._tr("Uygulamalar", "Applications"))
        self.module_combo.append("desktop", self._tr("Masaüstü", "Desktop"))
        self.module_combo.set_active_id("all")
        self.module_combo.connect("changed", self._on_module_changed)
        self.module_combo.set_halign(Gtk.Align.START)
        filter_bar.pack_start(self.module_combo, False, False, 0)
        diag_box.pack_start(filter_bar, False, False, 0)

        self.diag_stack = Gtk.Stack()
        # Status pages must be mutually exclusive.  A cross-fade briefly
        # paints the empty child over populated rows and can be captured as
        # a false "No issues detected" state while data is already present.
        self.diag_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        diag_box.pack_start(self.diag_stack, True, True, 0)

        diag_scroller = Gtk.ScrolledWindow()
        diag_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        diag_scroller.set_min_content_height(240)
        self.diag_list = Gtk.ListBox()
        self.diag_list.get_style_context().add_class("kit-list-card")
        self.diag_list.get_style_context().add_class("ds-surface")
        self.diag_list.set_selection_mode(Gtk.SelectionMode.NONE)
        diag_scroller.add(self.diag_list)
        self.diag_stack.add_named(diag_scroller, "list")

        self.diag_empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.diag_stack.add_named(self.diag_empty, "empty")
        self.diagnostics_tab = Gtk.Label()
        self.sub_notebook.append_page(diag_box, self.diagnostics_tab)

        # Tab 2: Journalctl Logs
        log_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        log_box.set_margin_top(10)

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
        self.log_query_btn.get_style_context().add_class("suggested-action")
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
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        log_scroller.add(self.log_view)
        log_box.pack_start(log_scroller, True, True, 0)
        self.logs_tab = Gtk.Label()
        self.sub_notebook.append_page(log_box, self.logs_tab)
        self.refresh_texts()
        self._update_status()

    def _update_status(self) -> None:
        if self._loading:
            text = self._tr("Tanılama taraması sürüyor…", "Diagnostics scan in progress…")
        elif not self._has_loaded:
            text = self._tr(
                "Başlangıç, servis ve masaüstü sorunlarını görmek için taramayı başlatın.",
                "Run a scan to inspect startup, service, and desktop issues.",
            )
        else:
            text = self._tr(
                f"{len(self.diagnostics)} sorun bulundu · günlükler ayrı bir sekmede incelenebilir",
                f"{len(self.diagnostics)} issues found · logs are available in the separate tab",
            )
        self.status.set_text(text)

    def refresh_disk_health(self) -> None:
        controller = getattr(self.window, "disk_health_page", None)
        if controller is None:
            return
        warnings = controller.warning_count()
        if warnings:
            label = self._tr(f"Disk sağlığı · {warnings} uyarılı disk", f"Disk health · {warnings} drives with alerts")
        else:
            label = self._tr("Fiziksel disk sağlığını görüntüle", "View physical disk health")
        self.disk_health_link.set_label(label)
        self.disk_health_link.set_visible(bool(warnings))

    def refresh_texts(self) -> None:
        self.diagnostics_tab.set_text(self._tr("Sorunlar", "Issues"))
        self.logs_tab.set_text(self._tr("Günlükler", "Logs"))
        for key, labels in {
            "all": ("Tümü", "All"), "error": ("Hata", "Error"),
            "warning": ("Uyarı", "Warning"), "info": ("Bilgi", "Info"),
        }.items():
            self.sev_buttons[key].set_label(self._tr(*labels))
        self.module_combo.handler_block_by_func(self._on_module_changed)
        for combo, active, choices in (
            (self.module_combo, self.module_filter, (
                ("all", "Tüm Modüller", "All Modules"), ("startup", "Başlangıç", "Startup"),
                ("services", "Servisler", "Services"), ("apps", "Uygulamalar", "Applications"),
                ("desktop", "Masaüstü", "Desktop"),
            )),
            (self.boot_combo, self.boot_combo.get_active_id() or "0", (
                ("0", "Geçerli Açılış", "Current Boot"), ("-1", "Önceki Açılış", "Previous Boot"),
            )),
            (self.prio_combo, self.prio_combo.get_active_id() or "", (
                ("", "Tüm Seviyeler", "All Levels"), ("err", "Hata", "Error"),
                ("warning", "Uyarı", "Warning"), ("info", "Bilgi", "Info"),
            )),
        ):
            combo.remove_all()
            for key, turkish, english in choices:
                combo.append(key, self._tr(turkish, english))
            combo.set_active_id(active)
        self.module_combo.handler_unblock_by_func(self._on_module_changed)
        self.header.set_texts(
            self._tr("Tanılama ve Günlükler", "Diagnostics & Logs"),
            self._tr(
                "Başlangıç, servis ve masaüstü sorunlarını yapılandırılmış olarak inceleyin; kullanıcı günlüklerini sorgulayın.",
                "Inspect structured startup, service, and desktop diagnostics, and query redacted user logs.",
            ),
        )
        self.scan_btn.set_label(self._tr("Taramayı Yenile", "Rescan"))
        self.log_search.set_placeholder_text(self._tr("Günlük metninde ara...", "Search logs..."))
        self.log_query_btn.set_label(self._tr("Sorgula", "Query"))
        self.log_copy_btn.set_label(self._tr("Kopyala", "Copy"))
        self.log_export_btn.set_label(self._tr("Dışa Aktar", "Export"))
        self._render_summary()
        self._render_diagnostics()
        self._update_status()

    def _on_sev_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if not button.get_active():
            if self.severity_filter == key:
                button.set_active(True)
            return
        self.severity_filter = key
        for k, b in self.sev_buttons.items():
            if k != key and b.get_active():
                b.set_active(False)
        self._render_diagnostics()

    def _on_module_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.module_filter = combo.get_active_id() or "all"
        self._render_diagnostics()

    def _render_summary(self) -> None:
        for child in list(self.summary_row.get_children()):
            self.summary_row.remove(child)
        if not self._has_loaded:
            err_v = warn_v = info_v = "—"
        else:
            counts = {"error": 0, "warning": 0, "info": 0}
            for item in self.diagnostics:
                sev, _ = classify_diagnostic(item)
                counts[sev] = counts.get(sev, 0) + 1
            err_v, warn_v, info_v = str(counts["error"]), str(counts["warning"]), str(counts["info"])

        values = ((self._tr("Hata", "Errors"), err_v), (self._tr("Uyarı", "Warnings"), warn_v),
                  (self._tr("Bilgi", "Information"), info_v))
        for title, count in values:
            label = Gtk.Label(label=f"{title} · {count}", xalign=0)
            label.get_style_context().add_class("dim-label")
            self.summary_row.pack_start(label, True, True, 0)
        self.summary_row.show_all()

    def cleanup(self) -> None:
        self._destroyed = True

    def reload_async(self) -> None:
        if getattr(self, "_fixture_mode", False) or self._loading:
            return
        self._loading = True
        self.scan_btn.set_sensitive(False)
        self._update_status()
        autostart_entries = list(getattr(self.window.startup_page, "entries", []))
        systemd_units = list(getattr(self.window.services_page, "user_units", []))

        def worker() -> None:
            dups = detect_duplicate_autostart_entries(autostart_entries)
            desktop_issues = detect_broken_desktop_entries()
            items = collect_diagnostics(
                autostart_entries=autostart_entries,
                duplicate_groups=dups,
                systemd_units=systemd_units,
                desktop_issues=desktop_issues,
            )
            if not self._destroyed:
                GLib.idle_add(self._on_diag_loaded, items)

        threading.Thread(target=worker, daemon=True).start()

    def _on_diag_loaded(self, items: list[DiagnosticItem]) -> bool:
        if self._destroyed:
            return False
        self._loading = False
        self.scan_btn.set_sensitive(True)
        self.diagnostics = items
        self._has_loaded = True
        self._update_status()
        self._render_summary()
        self._render_diagnostics()
        if hasattr(self.window, "refresh_overview_metrics"):
            self.window.refresh_overview_metrics()
        return False

    def _localized_item_copy(self, item: DiagnosticItem) -> tuple[str, str, str]:
        """Return (title, description, suggested_fix) without leaking raw internal codes."""
        tr = self._lang() == "tr"
        cat_titles = {
            "missing_executable": self._tr("Eksik Çalıştırılabilir Dosya", "Missing Executable"),
            "broken_symlink": self._tr("Bozuk Sembolik Bağlantı", "Broken Symbolic Link"),
            "invalid_working_dir": self._tr("Geçersiz Çalışma Dizini", "Invalid Working Directory"),
            "incompatible_condition": self._tr("Masaüstü Koşul Kuralı", "Desktop Condition Rule"),
            "duplicate_autostart": self._tr("Olası Yinelenen Başlangıç Girdisi", "Probable Duplicate Startup Entry"),
            "failed_service": self._tr("Başarısız Arka Plan Servisi", "Failed Background Service"),
            "watcher_conflict": self._tr("İzleyici Kilidi Çakışması", "Watcher Lock Conflict"),
            "broken_desktop": self._tr("Bozuk Masaüstü Kısayolu", "Broken Desktop Shortcut"),
        }
        cat_fixes = {
            "missing_executable": self._tr(
                "Başlangıç girdisinin Exec komutunu düzenleyin veya girdiyi devre dışı bırakın.",
                "Edit the startup entry Exec command or disable the entry.",
            ),
            "broken_symlink": self._tr(
                "Bozuk sembolik bağlantıyı kaldırın veya hedef dosyayı geri yükleyin.",
                "Remove the broken symbolic link or restore its target file.",
            ),
            "invalid_working_dir": self._tr(
                "Girdinin çalışma dizini (Path) alanını güncelleyin veya temizleyin.",
                "Update or clear the entry Path working directory.",
            ),
            "incompatible_condition": self._tr(
                "OnlyShowIn/NotShowIn koşulu nedeniyle bu oturumda atlanır; normal bir durumdur.",
                "Skipped in this session due to OnlyShowIn/NotShowIn; this is normal.",
            ),
            "duplicate_autostart": self._tr(
                "Çakışmayı önlemek için yinelenen girdilerden birini devre dışı bırakın.",
                "Disable one of the duplicate entries to avoid launching twice.",
            ),
            "failed_service": self._tr(
                "Servis ayrıntılarını ve günlüklerini inceleyerek yeniden başlatmayı deneyin.",
                "Inspect service details and logs, then try restarting the unit.",
            ),
            "watcher_conflict": self._tr(
                "Etkin masaüstü yerleşim izleyicisi kilidini kontrol edin.",
                "Check the active desktop layout watcher lock.",
            ),
        }
        title = cat_titles.get(item.category, item.category)
        if tr:
            desc = (
                item.detail.replace("Executable not found:", "Çalıştırılabilir dosya bulunamadı:")
                .replace("Invalid Path working directory:", "Geçersiz çalışma dizini:")
                .replace("Permission denied", "Erişim reddedildi")
            )
            desc = {
                "incompatible_condition": "OnlyShowIn / NotShowIn / TryExec koşulu geçerli masaüstü oturumuyla eşleşmiyor.",
                "broken_symlink": "Başlangıç dizinindeki sembolik bağlantı geçersiz bir hedefe işaret ediyor.",
            }.get(item.category, desc)
        else:
            desc = item.detail
        fix = cat_fixes.get(item.category, item.suggested_fix)
        return title, desc, fix

    def _associated_app_for_source(self, source: str):
        stem = Path(source).name.removesuffix(".desktop").casefold()
        for app in getattr(self.window, "applications", []):
            app_desk = Path(app.desktop_file).name.removesuffix(".desktop").casefold() if app.desktop_file else ""
            if app_desk and app_desk == stem:
                return app
        return None

    def _render_diagnostics(self) -> None:
        for child in list(self.diag_list.get_children()):
            self.diag_list.remove(child)

        filtered: list[tuple[DiagnosticItem, str, str]] = []
        for item in self.diagnostics:
            sev, mod = classify_diagnostic(item)
            if self.severity_filter != "all" and sev != self.severity_filter:
                continue
            if self.module_filter != "all" and mod != self.module_filter:
                continue
            filtered.append((item, sev, mod))

        if not filtered:
            self.diag_list.hide()
            for child in list(self.diag_empty.get_children()):
                self.diag_empty.remove(child)
            self.diag_empty.pack_start(
                empty_state(
                    self._tr("Sorun tespit edilmedi", "No issues detected"),
                    self._tr(
                        "Seçili filtrelerde başlangıç, servis veya masaüstü sorunu bulunamadı.",
                        "No startup, service, or desktop issues matched the selected filters.",
                    ),
                    icon_name="emblem-default-symbolic",
                ),
                True,
                True,
                0,
            )
            self.diag_empty.show_all()
            self.diag_stack.set_visible_child_name("empty")
            return

        mod_labels = {
            "startup": self._tr("Başlangıç", "Startup"),
            "services": self._tr("Servisler", "Services"),
            "apps": self._tr("Uygulamalar", "Applications"),
            "desktop": self._tr("Masaüstü", "Desktop"),
        }
        sev_labels = {
            "error": (self._tr("Hata", "Error"), "danger", "dialog-error-symbolic"),
            "warning": (self._tr("Uyarı", "Warning"), "warning", "dialog-warning-symbolic"),
            "info": (self._tr("Bilgi", "Info"), "info", "dialog-information-symbolic"),
        }

        for item, sev, mod in filtered:
            row = Gtk.ListBoxRow()
            outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            outer.set_margin_top(10)
            outer.set_margin_bottom(10)
            outer.set_margin_start(12)
            outer.set_margin_end(12)

            sev_text, sev_role, icon_name = sev_labels[sev]
            icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.LARGE_TOOLBAR)
            icon.set_valign(Gtk.Align.START)
            outer.pack_start(icon, False, False, 0)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            top_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            cat_title, desc_text, fix_text = self._localized_item_copy(item)
            title = Gtk.Label(label=f"{item.title} — {cat_title}", xalign=0)
            title.set_line_wrap(True)
            title.get_style_context().add_class("ds-card-title")
            top_line.pack_start(title, True, True, 0)
            top_line.pack_end(status_badge(mod_labels[mod], role="neutral"), False, False, 0)
            top_line.pack_end(status_badge(sev_text, role=sev_role), False, False, 0)
            col.pack_start(top_line, False, False, 0)

            desc_lbl = Gtk.Label(label=desc_text, xalign=0)
            desc_lbl.set_line_wrap(True)
            desc_lbl.get_style_context().add_class("dim-label")
            col.pack_start(desc_lbl, False, False, 0)

            fix_lbl = Gtk.Label(
                label=f"{self._tr('Önerilen çözüm', 'Suggested fix')}: {fix_text}",
                xalign=0,
            )
            fix_lbl.set_line_wrap(True)
            col.pack_start(fix_lbl, False, False, 0)

            nav_row = responsive_flowbox(spacing=6, max_per_line=4)
            if mod == "startup":
                btn = Gtk.Button(label=self._tr("Başlangıç girdisini incele", "Inspect Startup Entry"))
                btn.connect("clicked", lambda _b: self.window._navigate_to("startup"))
                nav_row.add(btn)
            elif mod == "services":
                btn_svc = Gtk.Button(label=self._tr("Servis ayrıntılarını aç", "Open Service Details"))
                btn_svc.connect("clicked", lambda _b: self.window._navigate_to("services"))
                nav_row.add(btn_svc)
                btn_log = Gtk.Button(label=self._tr("Günlükleri görüntüle", "View Logs"))
                btn_log.connect("clicked", lambda _b, src=item.source: self._open_logs_for_unit(src))
                nav_row.add(btn_log)
            elif mod == "apps":
                btn_app = Gtk.Button(label=self._tr("Uygulama envanterinde aç", "Open in App Inventory"))
                btn_app.connect("clicked", lambda _b: self.window._navigate_to("applications"))
                nav_row.add(btn_app)

            assoc_app = self._associated_app_for_source(item.source)
            if assoc_app is not None:
                btn_sd = Gtk.Button(label=self._tr("SourceDock'ta incele", "Inspect in SourceDock"))
                btn_sd.connect("clicked", lambda _b, a=assoc_app: self.window.request_sourcedock("details", desktop_id_for_app(a)))
                nav_row.add(btn_sd)
            col.pack_start(nav_row, False, False, 0)

            exp = Gtk.Expander(label=self._tr("Teknik Ayrıntılar", "Technical Details"))
            det = Gtk.Label(label=f"{item.source}\n{item.detail}", xalign=0)
            det.set_line_wrap(True)
            det.set_selectable(True)
            det.get_style_context().add_class("dim-label")
            exp.add(det)
            col.pack_start(exp, False, False, 0)

            outer.pack_start(col, True, True, 0)
            row.add(outer)
            self.diag_list.add(row)

        self.diag_list.show_all()
        self.diag_empty.hide()
        self.diag_stack.set_visible_child_name("list")

    def _open_logs_for_unit(self, unit_name: str) -> None:
        self.sub_notebook.set_current_page(1)
        self.log_search.set_text(unit_name)
        self.load_logs_async()

    def load_logs_async(self) -> None:
        boot = int(self.boot_combo.get_active_id() or "0")
        prio = self.prio_combo.get_active_id() or ""
        needle = self.log_search.get_text().strip()

        def worker() -> None:
            recs = query_user_journal(boot_offset=boot, priority=prio, limit=200, search=needle)
            text = export_journal_text(recs)
            if not self._destroyed:
                GLib.idle_add(self._on_logs_loaded, text)

        threading.Thread(target=worker, daemon=True).start()

    def _on_logs_loaded(self, text: str) -> bool:
        if self._destroyed:
            return False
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
