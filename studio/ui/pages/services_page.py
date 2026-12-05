"""Redesigned Background Services page controller (Faz 6.2)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import shutil
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from studio.core.history import ActionHistoryStore
from studio.startup.journal_reader import export_journal_text, query_user_journal
from studio.startup.process_metrics import (
    ProcessSample,
    match_process_confidence,
    measure_cpu_percent,
    read_proc_sample,
)
from studio.startup.systemd_user import (
    SystemdUnitInfo,
    can_mutate_unit,
    list_systemd_units,
    run_user_unit_action,
)
from studio.ui.components import status_badge
from studio.ui.presentation import (
    ContextActionMenu,
    ManagementColumn,
    ManagementList,
    OverflowMenuButton,
    bind_row_context_menu,
    copy_to_clipboard,
)


_ENABLEMENT_MAP = {
    "enabled": ("Etkin", "Enabled", "success"),
    "enabled-runtime": ("Geçici Etkin", "Temporarily enabled", "info"),
    "disabled": ("Devre Dışı", "Disabled", "neutral"),
    "static": ("Statik", "Static", "info"),
    "masked": ("Maskeli", "Masked", "warning"),
    "masked-runtime": ("Geçici Maskeli", "Temporarily masked", "warning"),
    "generated": ("Üretilmiş", "Generated", "info"),
    "transient": ("Geçici", "Transient", "info"),
    "indirect": ("Dolaylı", "Indirect", "neutral"),
    "alias": ("Takma Ad", "Alias", "neutral"),
    "linked": ("Bağlı", "Linked", "info"),
}

_RESULT_MAP = {
    "success": ("Başarılı", "Succeeded"),
    "resources": ("Kaynak Hatası", "Resource error"),
    "timeout": ("Zaman Aşımı", "Timed out"),
    "exit-code": ("Çıkış Kodu Hatası", "Exit code error"),
    "signal": ("Sinyal ile Sonlandı", "Terminated by signal"),
    "core-dump": ("Çökme", "Crash"),
    "watchdog": ("Watchdog Zaman Aşımı", "Watchdog timeout"),
    "start-limit-hit": ("Başlatma Sınırı Aşıldı", "Start limit reached"),
}


def localize_enablement_state(state: str, language: str = "tr") -> tuple[str, str]:
    key = (state or "").strip().lower()
    turkish, english, role = _ENABLEMENT_MAP.get(key, ("Bilinmiyor", "Unknown", "neutral"))
    return (turkish if language == "tr" else english), role


def localize_runtime_state(active_state: str, sub_state: str, language: str = "tr") -> tuple[str, str]:
    active = (active_state or "").strip().lower()
    sub = (sub_state or "").strip().lower()
    if active == "failed" or sub == "failed":
        labels = ("Başarısız", "Failed", "danger")
    elif active == "active":
        labels = {
            "running": ("Çalışıyor", "Running", "success"),
            "exited": ("Tamamlandı", "Finished", "info"),
            "waiting": ("Beklemede", "Waiting", "info"),
            "listening": ("Dinliyor", "Listening", "info"),
        }.get(sub, ("Etkin", "Active", "success"))
    else:
        labels = {
            "activating": ("Başlatılıyor", "Starting", "warning"),
            "deactivating": ("Durduruluyor", "Stopping", "warning"),
            "reloading": ("Yeniden Yükleniyor", "Reloading", "info"),
            "inactive": ("Etkin Değil", "Stopped", "neutral"),
        }.get(active, ("Bilinmiyor", "Unknown", "neutral"))
    turkish, english, role = labels
    return (turkish if language == "tr" else english), role


def localize_result_state(result: str, language: str = "tr") -> str:
    turkish, english = _RESULT_MAP.get((result or "").strip().lower(), ("Bilinmiyor", "Unknown"))
    return turkish if language == "tr" else english


class ServicesPageController:
    """UI controller for the Background Services page."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore | None = None):
        self.window = window
        self.container = container
        self.history_store = history_store

        self.scope = "user"
        self.status_filter = "all"
        self.search_query = ""
        self.user_units: list[SystemdUnitInfo] = []
        self.system_units: list[SystemdUnitInfo] = []
        self.selected_unit: SystemdUnitInfo | None = None
        self._has_loaded = False
        self._loading = False
        self._unavailable_reason = ""
        self._prev_samples: dict[int, tuple[ProcessSample | None, int | None]] = {}
        self._sort_key: str | None = None
        self._sort_descending = False

        self._build_ui()

    def _lang(self) -> str:
        return getattr(getattr(self.window, "preferences", None), "language", "en")

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        # Keep the toolbar translatable from the moment the page is created.  The
        # shell may construct pages before the language preference is applied.
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda *_: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Arka Plan Servisleri", "Background Services"),
            self._tr(
                "Kullanıcı ve sistem systemd arka plan servislerini güvenli şekilde izleyin ve yönetin.",
                "Safely inspect and manage user and system systemd background services.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.summary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.container.pack_start(self.summary_row, False, False, 0)
        self._render_summary()

        # Toolbar: search, scope switcher, status filter (single row on >= 760px)
        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.filter_toolbar = toolbar
        toolbar.get_style_context().add_class("ds-surface")
        top_controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        scope_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        scope_box.get_style_context().add_class("linked")
        self.user_scope_btn = Gtk.RadioButton.new_with_label_from_widget(None, self._tr("Kullanıcı", "User"))
        self.user_scope_btn.set_mode(False)
        self.user_scope_btn.set_active(True)
        self.user_scope_btn.connect("toggled", self._on_scope_toggled, "user")

        self.system_scope_btn = Gtk.RadioButton.new_with_label_from_widget(
            self.user_scope_btn, self._tr("Sistem (Salt Okunur)", "System (Read-only)")
        )
        self.system_scope_btn.set_mode(False)
        self.system_scope_btn.connect("toggled", self._on_scope_toggled, "system")

        scope_box.pack_start(self.user_scope_btn, False, False, 0)
        scope_box.pack_start(self.system_scope_btn, False, False, 0)
        top_controls.pack_start(scope_box, False, False, 0)

        self.status_combo = Gtk.ComboBoxText()
        self.status_combo.append("all", self._tr("Tüm Durumlar", "All statuses"))
        self.status_combo.append("running", self._tr("Çalışanlar", "Running"))
        self.status_combo.append("failed", self._tr("Başarısızlar", "Failed"))
        self.status_combo.append("enabled", self._tr("Etkinleştirilmiş", "Enabled"))
        self.status_combo.append("disabled", self._tr("Devre Dışı", "Disabled"))
        self.status_combo.set_active_id("all")
        self.status_combo.connect("changed", self._on_status_combo_changed)
        top_controls.pack_start(self.status_combo, False, False, 0)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_hexpand(True)
        self.search_entry.set_placeholder_text(self._tr("Servis adı veya açıklama ara...", "Search service name or description..."))
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, True, True, 0)
        toolbar.pack_end(top_controls, False, False, 0)
        self.container.pack_start(toolbar, False, False, 0)
        self.container.connect(
            "size-allocate",
            lambda _w, alloc: toolbar.set_orientation(
                Gtk.Orientation.HORIZONTAL if (alloc and alloc.width >= 700) else Gtk.Orientation.VERTICAL
            ),
        )

        # Content stack: loading / list / empty / unavailable
        self.list_stack = Gtk.Stack()
        self.list_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        loading_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        loading_box.set_valign(Gtk.Align.CENTER)
        loading_box.set_halign(Gtk.Align.CENTER)
        loading_box.set_margin_top(36)
        loading_box.set_margin_bottom(36)
        self.loading_spinner = Gtk.Spinner()
        self.loading_spinner.set_size_request(28, 28)
        loading_label = Gtk.Label(label=self._tr("Servis listesi yükleniyor...", "Loading service list..."))
        self.loading_label = loading_label
        loading_label.get_style_context().add_class("dim-label")
        loading_box.pack_start(self.loading_spinner, False, False, 0)
        loading_box.pack_start(loading_label, False, False, 0)
        self.list_stack.add_named(loading_box, "loading")

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(260)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.get_style_context().add_class("ds-surface")
        self.listbox.connect("row-selected", self._on_row_selected)
        self._context_menu = ContextActionMenu(self.listbox)
        bind_row_context_menu(
            self.listbox,
            self._context_menu,
            lambda r: self._service_context_items(getattr(r, "unit_info", None))
            if getattr(r, "unit_info", None) is not None
            else [],
        )
        self.management_list = ManagementList(
            (
                ManagementColumn(self._tr("Servis", "Service"), 0, True),
                ManagementColumn(self._tr("Tür", "Type"), 86, False, False),
                ManagementColumn(self._tr("Çalışma durumu", "Runtime status"), 120, False, False),
                ManagementColumn(self._tr("Başlangıç durumu", "Startup status"), 120, False, False),
                ManagementColumn(self._tr("İşlemler", "Actions"), 52, False, False),
            ),
            self.listbox,
        )
        scroll.add(self.management_list)
        self.management_list.set_sort_handler(self._on_sort)
        self.list_stack.add_named(scroll, "list")

        # Empty state
        empty_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        empty_card.set_valign(Gtk.Align.CENTER)
        empty_card.set_halign(Gtk.Align.CENTER)
        empty_card.set_margin_top(28)
        empty_card.set_margin_bottom(28)
        empty_card.get_style_context().add_class("ds-surface")
        empty_card.get_style_context().add_class("ds-surface")
        empty_icon = Gtk.Image.new_from_icon_name("system-run-symbolic", Gtk.IconSize.DIALOG)
        empty_icon.set_pixel_size(40)
        empty_icon.get_style_context().add_class("dim-label")
        self.empty_title_label = Gtk.Label(label=self._tr("Görüntülenecek servis yok", "No services to display"))
        self.empty_title_label.get_style_context().add_class("ds-section-title")
        self.empty_desc_label = Gtk.Label(label=self._tr("Bu kapsamda henüz servis bulunamadı.", "No services were found in this scope yet."))
        self.empty_desc_label.get_style_context().add_class("dim-label")
        self.empty_desc_label.set_line_wrap(True)
        self.clear_filters_btn = Gtk.Button(label=self._tr("Filtreleri Temizle", "Clear filters"))
        self.clear_filters_btn.get_style_context().add_class("kit-secondary-action")
        self.clear_filters_btn.set_halign(Gtk.Align.CENTER)
        self.clear_filters_btn.connect("clicked", lambda *_: self._clear_filters())
        empty_card.pack_start(empty_icon, False, False, 0)
        empty_card.pack_start(self.empty_title_label, False, False, 0)
        empty_card.pack_start(self.empty_desc_label, False, False, 0)
        empty_card.pack_start(self.clear_filters_btn, False, False, 0)
        self.list_stack.add_named(empty_card, "empty")

        # Unavailable / systemd error state
        unavail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        unavail_card.set_valign(Gtk.Align.CENTER)
        unavail_card.set_halign(Gtk.Align.CENTER)
        unavail_card.set_margin_top(28)
        unavail_card.set_margin_bottom(28)
        unavail_card.get_style_context().add_class("ds-surface")
        unavail_card.get_style_context().add_class("ds-surface")
        unavail_icon = Gtk.Image.new_from_icon_name("dialog-warning-symbolic", Gtk.IconSize.DIALOG)
        unavail_icon.set_pixel_size(40)
        self.unavail_title_label = Gtk.Label(label=self._tr("Systemd servis yöneticisine erişilemiyor", "The systemd service manager is unavailable"))
        self.unavail_title_label.get_style_context().add_class("ds-section-title")
        self.unavail_desc_label = Gtk.Label(
            label=self._tr("Bu oturumda systemctl veya kullanıcı D-Bus oturumu kullanılamıyor.", "systemctl or the user D-Bus session is unavailable in this session.")
        )
        self.unavail_desc_label.get_style_context().add_class("dim-label")
        self.unavail_desc_label.set_line_wrap(True)
        self.unavail_desc_label.set_max_width_chars(60)
        retry_btn = Gtk.Button(label=self._tr("Tekrar Dene", "Try again"))
        self.retry_btn = retry_btn
        retry_btn.get_style_context().add_class("kit-secondary-action")
        retry_btn.set_halign(Gtk.Align.CENTER)
        retry_btn.connect("clicked", lambda *_: self.reload_async())
        unavail_card.pack_start(unavail_icon, False, False, 0)
        unavail_card.pack_start(self.unavail_title_label, False, False, 0)
        unavail_card.pack_start(self.unavail_desc_label, False, False, 0)
        unavail_card.pack_start(retry_btn, False, False, 0)
        self.list_stack.add_named(unavail_card, "unavailable")

        self.container.pack_start(self.list_stack, True, True, 0)

        # Selected service detail card (hidden until a row is selected)
        self.detail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.detail_card.get_style_context().add_class("ds-surface")
        self.detail_card.get_style_context().add_class("ds-surface")
        self.detail_card.set_no_show_all(True)
        self.detail_card.set_visible(False)

        detail_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        detail_title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.detail_name_label = Gtk.Label(label="")
        self.detail_name_label.set_xalign(0)
        self.detail_name_label.get_style_context().add_class("ds-section-title")
        self.detail_desc_label = Gtk.Label(label="")
        self.detail_desc_label.set_xalign(0)
        self.detail_desc_label.set_line_wrap(True)
        self.detail_desc_label.get_style_context().add_class("dim-label")
        detail_title_box.pack_start(self.detail_name_label, False, False, 0)
        detail_title_box.pack_start(self.detail_desc_label, False, False, 0)
        detail_top.pack_start(detail_title_box, True, True, 0)

        self.detail_badges_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.detail_badges_box.set_valign(Gtk.Align.START)
        detail_top.pack_end(self.detail_badges_box, False, False, 0)
        self.detail_card.pack_start(detail_top, False, False, 0)

        self.detail_grid = Gtk.Grid(column_spacing=24, row_spacing=6)
        self.detail_fields: dict[str, Gtk.Label] = {}
        field_defs = [
            ("pid", "Ana PID", 0, 0),
            ("cpu", "CPU Kullanımı", 0, 1),
            ("ram", "Bellek (RAM)", 0, 2),
            ("uptime", "Son Başlatma", 1, 0),
            ("result", "Sonuç Durumu", 1, 1),
            ("unit_file", "Birim Dosyası", 1, 2),
        ]
        for key, caption, row, col in field_defs:
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cap_lbl = Gtk.Label(label=caption)
            cap_lbl.set_xalign(0)
            cap_lbl.get_style_context().add_class("dim-label")
            val_lbl = Gtk.Label(label="—")
            val_lbl.set_xalign(0)
            val_lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            val_lbl.set_selectable(True)
            cell.pack_start(cap_lbl, False, False, 0)
            cell.pack_start(val_lbl, False, False, 0)
            self.detail_grid.attach(cell, col, row, 1, 1)
            self.detail_fields[key] = val_lbl
        self.detail_card.pack_start(self.detail_grid, False, False, 0)

        # Action row inside detail card
        self.detail_actions_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.readonly_notice_label = Gtk.Label(label=self._tr("Sistem veya korumalı birimler salt okunurdur.", "System or protected units are read-only."))
        self.readonly_notice_label.get_style_context().add_class("dim-label")
        self.readonly_notice_label.set_xalign(0)
        self.detail_actions_row.pack_start(self.readonly_notice_label, False, False, 0)

        self.logs_btn = Gtk.Button(label=self._tr("Günlükler", "Logs"))
        self.logs_btn.get_style_context().add_class("kit-secondary-action")
        self.logs_btn.connect("clicked", self._on_logs_clicked)
        self.detail_actions_row.pack_end(self.logs_btn, False, False, 0)

        self.toggle_enable_btn = Gtk.Button(label=self._tr("Etkinleştir", "Enable"))
        self.toggle_enable_btn.get_style_context().add_class("kit-secondary-action")
        self.toggle_enable_btn.connect("clicked", self._on_toggle_enable_clicked)
        self.detail_actions_row.pack_end(self.toggle_enable_btn, False, False, 0)

        self.restart_btn = Gtk.Button(label=self._tr("Yeniden Başlat", "Restart"))
        self.restart_btn.get_style_context().add_class("kit-secondary-action")
        self.restart_btn.connect("clicked", lambda *_: self._run_action("restart"))
        self.detail_actions_row.pack_end(self.restart_btn, False, False, 0)

        self.stop_btn = Gtk.Button(label=self._tr("Durdur", "Stop"))
        self.stop_btn.get_style_context().add_class("destructive-action")
        self.stop_btn.connect("clicked", lambda *_: self._run_action("stop"))
        self.detail_actions_row.pack_end(self.stop_btn, False, False, 0)

        self.start_btn = Gtk.Button(label=self._tr("Başlat", "Start"))
        self.start_btn.get_style_context().add_class("suggested-action")
        self.start_btn.connect("clicked", lambda *_: self._run_action("start"))
        self.detail_actions_row.pack_end(self.start_btn, False, False, 0)

        self.detail_card.pack_start(self.detail_actions_row, False, False, 0)
        self.container.pack_start(self.detail_card, False, False, 0)

    def refresh_texts(self) -> None:
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.header.set_texts(
            self._tr("Arka Plan Servisleri", "Background Services"),
            self._tr(
                "Kullanıcı ve sistem systemd arka plan servislerini güvenli şekilde izleyin ve yönetin.",
                "Safely inspect and manage user and system systemd background services.",
            ),
        )
        self.user_scope_btn.set_label(self._tr("Kullanıcı", "User"))
        self.system_scope_btn.set_label(self._tr("Sistem (Salt Okunur)", "System (Read-only)"))
        self.loading_label.set_text(self._tr("Servis listesi yükleniyor...", "Loading service list..."))
        self.empty_title_label.set_text(self._tr("Görüntülenecek servis yok", "No services to display"))
        self.empty_desc_label.set_text(self._tr("Bu kapsamda henüz servis bulunamadı.", "No services were found in this scope yet."))
        self.clear_filters_btn.set_label(self._tr("Filtreleri Temizle", "Clear filters"))
        self.unavail_title_label.set_text(self._tr("Systemd servis yöneticisine erişilemiyor", "The systemd service manager is unavailable"))
        self.unavail_desc_label.set_text(self._tr("Bu oturumda systemctl veya kullanıcı D-Bus oturumu kullanılamıyor.", "systemctl or the user D-Bus session is unavailable in this session."))
        self.retry_btn.set_label(self._tr("Tekrar Dene", "Try again"))
        self.readonly_notice_label.set_text(self._tr("Sistem veya korumalı birimler salt okunurdur.", "System or protected units are read-only."))
        self.logs_btn.set_label(self._tr("Günlükler", "Logs"))
        self.toggle_enable_btn.set_label(self._tr("Etkinleştir", "Enable"))
        self.restart_btn.set_label(self._tr("Yeniden Başlat", "Restart"))
        self.stop_btn.set_label(self._tr("Durdur", "Stop"))
        self.start_btn.set_label(self._tr("Başlat", "Start"))
        active_status = self.status_filter
        self.status_combo.remove_all()
        for key, label in (
            ("all", self._tr("Tüm Durumlar", "All statuses")),
            ("running", self._tr("Çalışanlar", "Running")),
            ("failed", self._tr("Başarısızlar", "Failed")),
            ("enabled", self._tr("Etkinleştirilmiş", "Enabled")),
            ("disabled", self._tr("Devre Dışı", "Disabled")),
        ):
            self.status_combo.append(key, label)
        self.status_combo.set_active_id(active_status)
        self.search_entry.set_placeholder_text(self._tr("Servis adı veya açıklama ara...", "Search service name or description..."))
        self._render_summary()
        self._render_list()
        self._render_detail_panel()

    def _set_status_filter(self, key: str) -> None:
        self.status_filter = key
        if self.status_combo.get_active_id() != key:
            self.status_combo.set_active_id(key)
        self._render_list()

    def _clear_filters(self) -> None:
        self.status_filter = "all"
        self.search_query = ""
        self.status_combo.set_active_id("all")
        self.search_entry.set_text("")
        self._render_list()

    def _on_scope_toggled(self, btn: Gtk.ToggleButton, scope: str) -> None:
        if not btn.get_active():
            return
        self.scope = scope
        self.selected_unit = None
        self._render_detail_panel()
        if scope == "system" and not self.system_units:
            self.reload_async()
        else:
            self._render_summary()
            self._render_list()

    def _on_status_combo_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.status_filter = combo.get_active_id() or "all"
        self._render_list()

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_query = entry.get_text().strip().lower()
        self._render_list()

    def _probe_systemd_unavailable(self, scope: str) -> str:
        if shutil.which("systemctl") is None:
            return "Sistemde 'systemctl' komutu bulunamadı."
        flag = "--user" if scope == "user" else "--system"
        try:
            res = subprocess.run(
                ["systemctl", flag, "list-units", "--type=service", "--no-pager"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if res.returncode != 0:
                detail = (res.stderr or res.stdout or "").strip()
                return detail or f"systemctl {flag} komutu hata kodu {res.returncode} ile sonlandı."
        except Exception as exc:
            return str(exc)
        return ""

    def reload_async(self) -> None:
        if self._loading:
            return
        self._loading = True
        self._unavailable_reason = ""
        self.refresh_btn.set_sensitive(False)
        self.list_stack.set_visible_child_name("loading")
        self.loading_spinner.start()

        scope = self.scope

        def worker() -> None:
            error_reason = ""
            units: list[SystemdUnitInfo] = []
            try:
                if shutil.which("systemctl") is None:
                    error_reason = "Sistemde 'systemctl' komutu bulunamadı."
                else:
                    units = list_systemd_units(scope=scope, include_details=True)
                    if not units:
                        error_reason = self._probe_systemd_unavailable(scope)
            except Exception as exc:
                error_reason = str(exc)
            GLib.idle_add(self._on_loaded, scope, units, error_reason)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(
        self, scope: str, units: list[SystemdUnitInfo], error_reason: str = ""
    ) -> bool:
        self._loading = False
        self._has_loaded = True
        self.loading_spinner.stop()
        self.refresh_btn.set_sensitive(True)
        self._unavailable_reason = error_reason

        if scope == "user":
            self.user_units = units
        else:
            self.system_units = units

        # Keep selection synced if unit still exists
        if self.selected_unit is not None:
            current_name = self.selected_unit.name
            self.selected_unit = next((u for u in units if u.name == current_name), None)

        self._render_summary()
        self._render_list()
        self._render_detail_panel()
        return False

    def _current_units(self) -> list[SystemdUnitInfo]:
        return self.user_units if self.scope == "user" else self.system_units

    def _filtered_units(self) -> list[SystemdUnitInfo]:
        units = self._current_units()
        filtered: list[SystemdUnitInfo] = []
        for unit in units:
            if self.search_query:
                haystack = f"{unit.name} {unit.description}".lower()
                if self.search_query not in haystack:
                    continue
            if self.status_filter == "running":
                if not (unit.active_state == "active" and unit.sub_state == "running"):
                    continue
            elif self.status_filter == "failed":
                if unit.active_state != "failed" and unit.sub_state != "failed":
                    continue
            elif self.status_filter == "enabled":
                if not unit.unit_file_state.startswith("enabled"):
                    continue
            elif self.status_filter == "disabled":
                if unit.unit_file_state != "disabled":
                    continue
            filtered.append(unit)
        if self._sort_key is not None:
            filtered.sort(key=lambda unit: str(getattr(unit, self._sort_key, "")).casefold(), reverse=self._sort_descending)
        return filtered

    def _on_sort(self, index: int, descending: bool) -> None:
        self._sort_key = ("name", "name", "active_state", "unit_file_state", "name")[index]
        self._sort_descending = descending
        self._render_list()

    def _render_summary(self) -> None:
        for child in list(self.summary_row.get_children()):
            self.summary_row.remove(child)

        if not self._has_loaded or self._unavailable_reason:
            run_val = fail_val = en_val = "—"
        else:
            units = self._current_units()
            run_val = str(
                sum(1 for u in units if u.active_state == "active" and u.sub_state == "running")
            )
            fail_val = str(
                sum(1 for u in units if u.active_state == "failed" or u.sub_state == "failed")
            )
            en_val = str(sum(1 for u in units if u.unit_file_state.startswith("enabled")))

        for title, value, status in (
            (self._tr("Çalışan", "Running"), run_val, "running"),
            (self._tr("Başarısız", "Failed"), fail_val, "failed"),
            (self._tr("Etkin", "Enabled"), en_val, "enabled"),
        ):
            button = Gtk.Button()
            button.connect("clicked", lambda _button, key=status: self._set_status_filter(key))
            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            content.pack_start(Gtk.Label(label=title), False, False, 0)
            content.pack_start(status_badge(value, "neutral"), False, False, 0)
            button.add(content)
            self.summary_row.pack_start(button, False, False, 0)
        self.summary_row.show_all()

    def _unit_icon_name(self, unit: SystemdUnitInfo) -> str:
        if unit.active_state == "failed" or unit.sub_state == "failed":
            return "dialog-error-symbolic"
        if unit.scope == "system" or not can_mutate_unit(unit)[0]:
            return "emblem-readonly-symbolic"
        if unit.active_state == "active" and unit.sub_state == "running":
            return "media-playback-start-symbolic"
        return "system-run-symbolic"

    def _render_list(self) -> None:
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)

        if self._unavailable_reason:
            self.unavail_desc_label.set_text(self._tr(
                "Bu oturumda systemd servisleri okunamadı.", "Could not read systemd services in this session.",
            ))
            self.unavail_desc_label.set_tooltip_text(self._unavailable_reason)
            self.list_stack.set_visible_child_name("unavailable")
            return

        all_units = self._current_units()
        units = self._filtered_units()

        if not units:
            if all_units and (self.search_query or self.status_filter != "all"):
                self.empty_title_label.set_text(self._tr("Eşleşen servis bulunamadı", "No matching services found"))
                self.empty_desc_label.set_text(
                    self._tr("Arama terimini veya durum filtresini temizleyin.", "Clear the search or status filter.")
                )
                self.clear_filters_btn.set_visible(True)
            else:
                self.empty_title_label.set_text(self._tr("Görüntülenecek servis yok", "No services to display"))
                self.empty_desc_label.set_text(
                    self._tr("Bu kapsamda systemd servisi bulunamadı.", "No systemd services were found in this scope.")
                )
                self.clear_filters_btn.set_visible(False)
            self.list_stack.set_visible_child_name("empty")
            return

        selected_row: Gtk.ListBoxRow | None = None
        for unit in units:
            row = Gtk.ListBoxRow()
            row.unit_info = unit  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            box.set_margin_start(12)
            box.set_margin_end(12)

            icon = Gtk.Image.new_from_icon_name(
                self._unit_icon_name(unit), Gtk.IconSize.LARGE_TOOLBAR
            )
            icon.set_pixel_size(22)
            box.pack_start(icon, False, False, 0)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            primary_text = unit.description if unit.description else unit.name
            secondary_text = unit.name if unit.description else (
                self._tr("Zamanlayıcı (timer)", "Timer") if unit.name.endswith(".timer") else self._tr("Servis", "Service")
            )
            name_lbl = Gtk.Label(label=primary_text)
            name_lbl.set_xalign(0)
            name_lbl.set_max_width_chars(38)
            name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            name_lbl.set_tooltip_text(f"{unit.name}\n{unit.description or ''}".strip())
            name_lbl.get_style_context().add_class("ds-card-title")

            desc_lbl = Gtk.Label(label=secondary_text)
            desc_lbl.set_xalign(0)
            desc_lbl.set_max_width_chars(44)
            desc_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            desc_lbl.set_tooltip_text(unit.name)
            desc_lbl.get_style_context().add_class("dim-label")
            text_col.pack_start(name_lbl, False, False, 0)
            text_col.pack_start(desc_lbl, False, False, 0)
            box.pack_start(text_col, True, True, 0)

            kind_lbl = Gtk.Label(
                label=self._tr("Zamanlayıcı", "Timer") if unit.name.endswith(".timer") else self._tr("Servis", "Service"),
                xalign=0,
            )
            kind_lbl.get_style_context().add_class("ds-technical-text")
            box.pack_start(ManagementList.cell(kind_lbl, 86), False, False, 0)

            en_text, en_role = localize_enablement_state(unit.unit_file_state, self._lang())
            rt_text, rt_role = localize_runtime_state(unit.active_state, unit.sub_state, self._lang())
            runtime_cell = ManagementList.cell(status_badge(rt_text, rt_role), 120)
            startup_cell = ManagementList.cell(status_badge(en_text, en_role), 120)
            svc_menu = OverflowMenuButton(
                self._service_context_items(unit),
                tooltip=self._tr("Servis işlemleri", "Service actions"),
                accessible_name=self._tr(f"{unit.name} işlemleri", f"Actions for {unit.name}"),
            )
            box.pack_start(runtime_cell, False, False, 0)
            box.pack_start(startup_cell, False, False, 0)
            box.pack_start(ManagementList.cell(svc_menu, 52), False, False, 0)

            row.add(box)
            self.listbox.add(row)
            if self.selected_unit is not None and unit.name == self.selected_unit.name:
                selected_row = row

        self.listbox.show_all()
        if selected_row is not None:
            self.listbox.select_row(selected_row)
        self.list_stack.set_visible_child_name("list")

    def _is_narrow_window(self) -> bool:
        get_size = getattr(self.window, "get_size", None)
        if callable(get_size):
            try:
                return int(get_size()[0]) < 1000
            except Exception:
                return False
        return False

    def _on_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_unit = getattr(row, "unit_info", None) if row is not None else None
        if self.selected_unit is not None and self._is_narrow_window():
            self.detail_card.set_visible(False)
            self._show_detail_dialog(self.selected_unit)
            return
        self._render_detail_panel()

    def _run_unit_menu_action(self, unit: SystemdUnitInfo, action: str) -> None:
        self.selected_unit = unit
        self._run_action(action)

    def _toggle_unit_enable_from_menu(self, unit: SystemdUnitInfo) -> None:
        self.selected_unit = unit
        self._on_toggle_enable_clicked(self.toggle_enable_btn)

    def _service_context_items(self, unit: SystemdUnitInfo) -> list[tuple]:
        mutable, _reason = can_mutate_unit(unit)
        is_running = unit.active_state == "active"
        is_enabled = unit.unit_file_state.startswith("enabled")
        is_timer = unit.name.endswith(".timer")
        items: list[tuple] = [
            (
                self._tr("Başlat", "Start"),
                lambda u=unit: self._run_unit_menu_action(u, "start"),
                mutable and not is_running,
                False,
                "media-playback-start-symbolic",
            ),
            (
                self._tr("Yeniden Başlat", "Restart"),
                lambda u=unit: self._run_unit_menu_action(u, "restart"),
                mutable and is_running and not is_timer,
                False,
                "view-refresh-symbolic",
            ),
            (
                self._tr("Durdur", "Stop"),
                lambda u=unit: self._run_unit_menu_action(u, "stop"),
                mutable and is_running,
                True,
                "media-playback-stop-symbolic",
            ),
            (
                self._tr("Devre Dışı Bırak", "Disable") if is_enabled else self._tr("Etkinleştir", "Enable"),
                lambda u=unit: self._toggle_unit_enable_from_menu(u),
                mutable,
                False,
                "preferences-system-symbolic",
            ),
            ("---", lambda: None, True, False),
            (
                self._tr("Günlükleri Görüntüle", "View Logs"),
                lambda u=unit: self._open_unit_logs_from_menu(u),
                True,
                False,
                "utilities-terminal-symbolic",
            ),
            (
                self._tr("Teknik Ayrıntılar", "Technical Details"),
                lambda u=unit: self._open_unit_details_from_menu(u),
                True,
                False,
                "dialog-information-symbolic",
            ),
            (
                self._tr("Unit Adını Kopyala", "Copy Unit Name"),
                lambda u=unit: copy_to_clipboard(self.listbox, u.name),
                True,
                False,
                "edit-copy-symbolic",
            ),
        ]
        return items

    def _open_unit_details_from_menu(self, unit: SystemdUnitInfo) -> None:
        dlg = Gtk.Dialog(
            title=unit.name,
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(500, 260)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        for k, v in (
            (self._tr("Unit Adı", "Unit Name"), unit.name),
            (self._tr("Açıklama", "Description"), unit.description or "—"),
            (self._tr("Kapsam", "Scope"), self._tr("Kullanıcı", "User") if unit.scope == "user" else self._tr("Sistem", "System")),
            (self._tr("Çalışma Durumu", "Runtime State"), f"{unit.active_state} ({unit.sub_state})"),
            (self._tr("Başlangıç Durumu", "Enablement"), unit.unit_file_state),
        ):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            kl = Gtk.Label(label=k, xalign=0)
            kl.get_style_context().add_class("ds-secondary-text")
            kl.set_size_request(130, -1)
            vl = Gtk.Label(label=v, xalign=0, wrap=True, selectable=True)
            row.pack_start(kl, False, False, 0)
            row.pack_start(vl, True, True, 0)
            box.pack_start(row, False, False, 0)
        dlg.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _open_unit_logs_from_menu(self, unit: SystemdUnitInfo) -> None:
        self.selected_unit = unit
        self._on_logs_clicked(self.logs_btn)

    def _show_detail_dialog(self, unit: SystemdUnitInfo) -> None:
        dialog = Gtk.Dialog(
            title=unit.name,
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button("Kapat", Gtk.ResponseType.CLOSE)
        dialog.set_default_size(480, 320)
        area = dialog.get_content_area()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)

        desc = Gtk.Label(label=unit.description or "Açıklama sağlanmadı", xalign=0)
        desc.set_line_wrap(True)
        desc.get_style_context().add_class("dim-label")
        box.pack_start(desc, False, False, 0)

        badges = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        en_text, en_role = localize_enablement_state(unit.unit_file_state, self._lang())
        rt_text, rt_role = localize_runtime_state(unit.active_state, unit.sub_state, self._lang())
        badges.pack_start(status_badge(en_text, en_role), False, False, 0)
        badges.pack_start(status_badge(rt_text, rt_role), False, False, 0)
        box.pack_start(badges, False, False, 0)

        pid_text = str(unit.main_pid) if unit.main_pid else "Yok"
        info = Gtk.Label(
            label=(
                f"Ana PID: {pid_text}\n"
                f"Son Başlatma: {unit.active_enter or 'Bilinmiyor'}\n"
                f"Sonuç: {localize_result_state(unit.result, self._lang())}\n"
                f"Birim Dosyası: {unit.fragment_path or 'Bilinmiyor'}"
            ),
            xalign=0,
        )
        info.set_line_wrap(True)
        info.set_selectable(True)
        box.pack_start(info, True, True, 0)

        mutable = can_mutate_unit(unit)[0]
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if mutable:
            if unit.active_state == "active":
                b_stop = Gtk.Button(label=self._tr("Durdur", "Stop"))
                b_stop.get_style_context().add_class("destructive-action")
                b_stop.connect("clicked", lambda *_: (dialog.response(Gtk.ResponseType.CLOSE), self._run_action("stop")))
                actions.pack_start(b_stop, False, False, 0)
            else:
                b_start = Gtk.Button(label=self._tr("Başlat", "Start"))
                b_start.get_style_context().add_class("suggested-action")
                b_start.connect("clicked", lambda *_: (dialog.response(Gtk.ResponseType.CLOSE), self._run_action("start")))
                actions.pack_start(b_start, False, False, 0)
            b_restart = Gtk.Button(label=self._tr("Yeniden Başlat", "Restart"))
            b_restart.connect("clicked", lambda *_: (dialog.response(Gtk.ResponseType.CLOSE), self._run_action("restart")))
            actions.pack_start(b_restart, False, False, 0)
        b_logs = Gtk.Button(label=self._tr("Günlükler", "Logs"))
        b_logs.connect("clicked", lambda *_: self._on_logs_clicked(b_logs))
        actions.pack_end(b_logs, False, False, 0)
        box.pack_start(actions, False, False, 0)

        area.pack_start(box, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _render_detail_panel(self) -> None:
        unit = self.selected_unit
        if unit is None:
            self.detail_card.set_visible(False)
            return

        self.detail_name_label.set_text(unit.name)
        self.detail_desc_label.set_text(unit.description or "Açıklama sağlanmadı")

        for child in list(self.detail_badges_box.get_children()):
            self.detail_badges_box.remove(child)
        en_text, en_role = localize_enablement_state(unit.unit_file_state, self._lang())
        rt_text, rt_role = localize_runtime_state(unit.active_state, unit.sub_state, self._lang())
        self.detail_badges_box.pack_start(status_badge(en_text, en_role), False, False, 0)
        self.detail_badges_box.pack_start(status_badge(rt_text, rt_role), False, False, 0)
        if unit.scope == "system":
            self.detail_badges_box.pack_start(
                status_badge(self._tr("Salt Okunur", "Read-only"), "warning"), False, False, 0
            )
        elif not can_mutate_unit(unit)[0]:
            self.detail_badges_box.pack_start(
                status_badge(self._tr("Korumalı", "Protected"), "warning"), False, False, 0
            )
        self.detail_badges_box.show_all()

        # Populate process/runtime fields
        pid_text = str(unit.main_pid) if unit.main_pid else "Yok"
        cpu_text = "Bilinmiyor"
        ram_text = "Bilinmiyor"
        if unit.main_pid:
            prev_sample, prev_total = self._prev_samples.get(unit.main_pid, (None, None))
            cpu_pct, cur_sample, total_now = measure_cpu_percent(
                unit.main_pid, prev_sample, prev_total
            )
            sample = cur_sample or read_proc_sample(unit.main_pid)
            self._prev_samples[unit.main_pid] = (sample, total_now)
            confidence = match_process_confidence(
                sample, expected_unit=unit.name, expected_main_pid=unit.main_pid
            )
            if sample is not None and confidence != "unknown":
                ram_text = f"{sample.rss_kib / 1024.0:.1f} MB"
                if cpu_pct is not None:
                    cpu_text = f"%{cpu_pct:.1f}"

        self.detail_fields["pid"].set_text(pid_text)
        self.detail_fields["cpu"].set_text(cpu_text)
        self.detail_fields["ram"].set_text(ram_text)
        self.detail_fields["uptime"].set_text(unit.active_enter or "Bilinmiyor")
        self.detail_fields["result"].set_text(localize_result_state(unit.result, self._lang()))
        self.detail_fields["unit_file"].set_text(unit.fragment_path or "Bilinmiyor")

        # Update action buttons visibility/sensitivity
        mutable = can_mutate_unit(unit)[0]
        is_active = unit.active_state == "active"
        is_enabled = unit.unit_file_state.startswith("enabled")

        self.readonly_notice_label.set_visible(not mutable)
        self.start_btn.set_visible(mutable and not is_active)
        self.stop_btn.set_visible(mutable and is_active)
        self.restart_btn.set_visible(mutable)
        self.toggle_enable_btn.set_visible(mutable)
        self.toggle_enable_btn.set_label("Devre Dışı Bırak" if is_enabled else "Etkinleştir")
        self.logs_btn.set_visible(True)

        self.detail_card.set_no_show_all(False)
        self.detail_card.show_all()
        # Re-apply conditional visibility after show_all()
        self.readonly_notice_label.set_visible(not mutable)
        self.start_btn.set_visible(mutable and not is_active)
        self.stop_btn.set_visible(mutable and is_active)
        self.restart_btn.set_visible(mutable)
        self.toggle_enable_btn.set_visible(mutable)

    def _on_toggle_enable_clicked(self, _btn: Gtk.Button) -> None:
        if self.selected_unit is None:
            return
        action = "disable" if self.selected_unit.unit_file_state.startswith("enabled") else "enable"
        self._run_action(action)

    def _run_action(self, action: str) -> None:
        unit = self.selected_unit
        if unit is None or not can_mutate_unit(unit)[0]:
            return
        res = run_user_unit_action(unit, action)
        if self.history_store is not None:
            self.history_store.record(
                category="services",
                action=action,
                target=unit.name,
                status="ok" if res.ok else "failed",
                detail=res.stderr or res.stdout or res.message,
            )
        if not res.ok:
            dialog = Gtk.MessageDialog(
                transient_for=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.OK,
                text="Servis işlemi başarısız oldu",
            )
            dialog.format_secondary_text(res.stderr or res.message)
            dialog.run()
            dialog.destroy()
        self.reload_async()

    def _on_logs_clicked(self, _btn: Gtk.Button) -> None:
        unit = self.selected_unit
        if unit is None:
            return
        records = query_user_journal(unit=unit.name, limit=200)
        text = export_journal_text(records) if records else "Bu birim için kullanıcı günlüğü kaydı bulunamadı."

        dialog = Gtk.Dialog(
            title=f"Günlükler — {unit.name}",
            transient_for=self.window,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button("Kapat", Gtk.ResponseType.CLOSE)
        dialog.set_default_size(720, 440)
        area = dialog.get_content_area()
        scroll = Gtk.ScrolledWindow()
        scroll.set_margin_top(10)
        scroll.set_margin_bottom(10)
        scroll.set_margin_start(10)
        scroll.set_margin_end(10)
        view = Gtk.TextView()
        view.set_editable(False)
        view.set_monospace(True)
        view.get_buffer().set_text(text)
        scroll.add(view)
        area.pack_start(scroll, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()
