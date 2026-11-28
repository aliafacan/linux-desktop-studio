"""Background Services (systemd user/system) page (Faz 3)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, inline_banner, page_header

from studio.core.history import ActionHistoryStore
from studio.ui.components import responsive_flowbox, status_badge
from studio.startup.journal_reader import export_journal_text, query_user_journal
from studio.startup.process_metrics import ProcessSample, match_process_confidence, measure_cpu_percent
from studio.startup.systemd_user import (
    SystemdUnitInfo,
    can_mutate_unit,
    list_systemd_units,
    run_user_unit_action,
)


class ServicesPageController:
    """Manages the Background Services (systemd user & read-only system) page."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.user_units: list[SystemdUnitInfo] = []
        self.system_units: list[SystemdUnitInfo] = []
        self.selected_unit: SystemdUnitInfo | None = None
        self.filter_mode = "user_service"
        self.search_text = ""
        self._loading = False
        self._proc_samples: dict[int, tuple[ProcessSample | None, int | None]] = {}
        self._cpu_pct_cache: dict[int, float | None] = {}
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = page_header(
            self._tr("Arka Plan Servisleri", "Background Services"),
            self._tr(
                "Kullanıcı systemd servisleri, timer'lar ve salt okunur sistem birimleri.",
                "User systemd services, timers, and read-only system units.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.container.pack_start(self.banner_box, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Servis veya birim ara...", "Search services or units..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, False, False, 0)

        chip_flow = responsive_flowbox(spacing=6, max_per_line=6)
        self.filter_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, tr_lbl, en_lbl in (
            ("user_service", "Servisler", "Services"),
            ("user_timer", "Timer'lar", "Timers"),
            ("user_socket", "Socket'ler", "Sockets"),
            ("failed", "Başarısız", "Failed"),
            ("system", "Sistem (Salt Okunur)", "System (Read-Only)"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_lbl, en_lbl))
            btn.get_style_context().add_class("filter-chip")
            if key == "user_service":
                btn.set_active(True)
            btn.connect("toggled", self._on_filter_toggled, key)
            chip_flow.add(btn)
            self.filter_buttons[key] = btn
        toolbar.pack_start(chip_flow, False, False, 0)
        self.container.pack_start(toolbar, False, False, 0)

        self.list_stack = Gtk.Stack()
        self.list_stack.set_vexpand(True)
        self.container.pack_start(self.list_stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(260)
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller.add(self.listbox)
        self.list_stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_stack.add_named(self.empty_holder, "empty")

        action_bar = responsive_flowbox(spacing=6, max_per_line=6)
        self.start_btn = Gtk.Button(label=self._tr("Başlat", "Start"))
        self.stop_btn = Gtk.Button(label=self._tr("Durdur", "Stop"))
        self.restart_btn = Gtk.Button(label=self._tr("Yeniden Başlat", "Restart"))
        self.enable_btn = Gtk.Button(label=self._tr("Etkinleştir", "Enable"))
        self.disable_btn = Gtk.Button(label=self._tr("Devre Dışı Bırak", "Disable"))
        self.logs_btn = Gtk.Button(label=self._tr("Günlükler", "Logs"))

        for btn, act in (
            (self.start_btn, "start"),
            (self.stop_btn, "stop"),
            (self.restart_btn, "restart"),
            (self.enable_btn, "enable"),
            (self.disable_btn, "disable"),
        ):
            btn.connect("clicked", self._on_unit_action, act)
            btn.set_sensitive(False)
            action_bar.add(btn)

        self.logs_btn.connect("clicked", self._on_view_logs)
        self.logs_btn.set_sensitive(False)
        action_bar.add(self.logs_btn)
        self.container.pack_start(action_bar, False, False, 0)

        self.detail_label = Gtk.Label(xalign=0)
        self.detail_label.set_line_wrap(True)
        self.detail_label.get_style_context().add_class("dim-label")
        self.container.pack_start(self.detail_label, False, False, 0)

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Arka Plan Servisleri", "Background Services"),
            self._tr(
                "Kullanıcı systemd servisleri, timer'lar ve salt okunur sistem birimleri.",
                "User systemd services, timers, and read-only system units.",
            ),
        )
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Servis veya birim ara...", "Search services or units..."))
        self.start_btn.set_label(self._tr("Başlat", "Start"))
        self.stop_btn.set_label(self._tr("Durdur", "Stop"))
        self.restart_btn.set_label(self._tr("Yeniden Başlat", "Restart"))
        self.enable_btn.set_label(self._tr("Etkinleştir", "Enable"))
        self.disable_btn.set_label(self._tr("Devre Dışı Bırak", "Disable"))
        self.logs_btn.set_label(self._tr("Günlükler", "Logs"))

    def reload_async(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.refresh_btn.set_sensitive(False)

        def worker() -> None:
            usr = list_systemd_units(scope="user", include_details=True)
            sys_u = list_systemd_units(scope="system", include_details=False)
            for u in usr:
                if u.main_pid > 0:
                    prev_s, prev_t = self._proc_samples.get(u.main_pid, (None, None))
                    pct, new_s, new_t = measure_cpu_percent(u.main_pid, prev_s, prev_t)
                    self._proc_samples[u.main_pid] = (new_s, new_t)
                    self._cpu_pct_cache[u.main_pid] = pct
            GLib.idle_add(self._on_loaded, usr, sys_u)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, usr: list[SystemdUnitInfo], sys_u: list[SystemdUnitInfo]) -> bool:
        self._loading = False
        self.refresh_btn.set_sensitive(True)
        self.user_units = usr
        self.system_units = sys_u
        self._render_list()
        if hasattr(self.window, "refresh_overview_metrics"):
            self.window.refresh_overview_metrics()
        return False

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().casefold()
        self._render_list()

    def _on_filter_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if not button.get_active():
            if self.filter_mode == key:
                button.set_active(True)
            return
        self.filter_mode = key
        for other_key, other_btn in self.filter_buttons.items():
            if other_key != key and other_btn.get_active():
                other_btn.set_active(False)
        self._render_list()

    def _visible_units(self) -> list[SystemdUnitInfo]:
        if self.filter_mode == "system":
            pool = self.system_units
        elif self.filter_mode == "failed":
            pool = [u for u in self.user_units if u.active_state == "failed"]
        elif self.filter_mode == "user_timer":
            pool = [u for u in self.user_units if u.unit_type == "timer"]
        elif self.filter_mode == "user_socket":
            pool = [u for u in self.user_units if u.unit_type == "socket"]
        else:
            pool = [u for u in self.user_units if u.unit_type == "service"]

        if not self.search_text:
            return pool
        return [u for u in pool if self.search_text in f"{u.name} {u.description}".casefold()]

    def _render_list(self) -> None:
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        units = self._visible_units()
        self.selected_unit = None
        self._update_action_buttons()

        if not units:
            for child in self.empty_holder.get_children():
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Birim bulunamadı", "No units found"),
                    self._tr("Bu filtre için eşleşen systemd birimi yok.", "No systemd units match this filter."),
                    icon_name="preferences-system-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.list_stack.set_visible_child_name("empty")
            return

        for unit in units:
            row = Gtk.ListBoxRow()
            row._systemd_unit = unit  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(10)
            box.set_margin_end(10)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title = Gtk.Label(label=unit.name, xalign=0)
            title.set_ellipsize(Pango.EllipsizeMode.END)
            text_col.pack_start(title, False, False, 0)

            meta_parts = [
                f"{self._tr('Etkinlik', 'UnitFile')}: {unit.unit_file_state}",
                f"{self._tr('Çalışma', 'Active')}: {unit.active_state}/{unit.sub_state}",
            ]
            if unit.main_pid > 0:
                cpu = self._cpu_pct_cache.get(unit.main_pid)
                cpu_str = f"{cpu:.1f}%" if cpu is not None else self._tr("Bilinmiyor", "Unknown")
                meta_parts.append(f"PID {unit.main_pid} • CPU: {cpu_str}")
            if unit.autostart_desktop_source:
                meta_parts.append(f"XDG: {unit.autostart_desktop_source}")
            if unit.is_read_only:
                meta_parts.append(self._tr("Salt Okunur", "Read-Only"))

            sub = Gtk.Label(label=" • ".join(meta_parts), xalign=0)
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            sub.get_style_context().add_class("dim-label")
            text_col.pack_start(sub, False, False, 0)
            box.pack_start(text_col, True, True, 0)
            row.add(box)
            self.listbox.add(row)

        self.listbox.show_all()
        self.list_stack.set_visible_child_name("list")

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_unit = getattr(row, "_systemd_unit", None) if row is not None else None
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        u = self.selected_unit
        if u is None:
            for b in (self.start_btn, self.stop_btn, self.restart_btn, self.enable_btn, self.disable_btn, self.logs_btn):
                b.set_sensitive(False)
            self.detail_label.set_text("")
            return

        mutable, reason = can_mutate_unit(u)
        self.start_btn.set_sensitive(mutable and u.active_state != "active")
        self.stop_btn.set_sensitive(mutable and u.active_state == "active")
        self.restart_btn.set_sensitive(mutable)
        self.enable_btn.set_sensitive(mutable and u.unit_file_state != "enabled")
        self.disable_btn.set_sensitive(mutable and u.unit_file_state == "enabled")
        self.logs_btn.set_sensitive(u.scope == "user")

        mem_str = (
            f"{u.memory_bytes / (1024 * 1024):.1f} MB"
            if u.memory_bytes is not None
            else self._tr("Bilinmiyor", "Unknown")
        )
        sample_pair = self._proc_samples.get(u.main_pid, (None, None))
        conf = match_process_confidence(
            sample_pair[0], expected_unit=u.name, expected_main_pid=u.main_pid
        )
        details = [
            f"{self._tr('Bellek', 'Memory')}: {mem_str}",
            f"{self._tr('Sonuç', 'Result')}: {u.result or '—'}",
            f"{self._tr('Süreç Eşleşmesi', 'Process Match')}: {conf}",
        ]
        if u.unit_type == "timer":
            details.append(f"Next: {u.next_trigger or '—'}")
        if not mutable:
            details.append(f"[{reason}]")
        self.detail_label.set_text("  •  ".join(details))

    def _on_unit_action(self, _btn: Gtk.Button, action: str) -> None:
        u = self.selected_unit
        if u is None:
            return
        try:
            run_user_unit_action(u, action)
            self.history_store.record(
                category="systemd", action=action, target=u.name, status="success"
            )
            self.reload_async()
        except Exception as exc:
            self.history_store.record(
                category="systemd", action=action, target=u.name, status="error", detail=str(exc)
            )

    def _on_view_logs(self, _btn: Gtk.Button) -> None:
        u = self.selected_unit
        if u is None:
            return
        records = query_user_journal(unit=u.name, limit=100)
        text = export_journal_text(records) or self._tr(
            "Bu birim için kullanıcı günlüğü bulunamadı.",
            "No user journal logs found for this unit.",
        )
        dialog = Gtk.Dialog(title=f"{u.name} — Logs", transient_for=self.window, modal=True)
        dialog.set_default_size(760, 460)
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        scroller = Gtk.ScrolledWindow()
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.get_buffer().set_text(text)
        scroller.add(tv)
        dialog.get_content_area().pack_start(scroller, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()
