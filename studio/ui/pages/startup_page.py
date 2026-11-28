"""XDG Autostart Manager page (Faz 2)."""

from __future__ import annotations

from pathlib import Path
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, inline_banner, page_header, resolve_symbolic_icon

from studio.core.app_inventory import open_in_sourcedock_details
from studio.core.history import ActionHistoryStore
from studio.ui.components import responsive_flowbox, status_badge
from studio.startup.xdg_autostart import (
    XdgAutostartEntry,
    create_xdg_autostart_entry,
    detect_duplicate_autostart_entries,
    list_xdg_autostart_entries,
    remove_user_xdg_autostart_entry,
    set_xdg_autostart_enabled,
    test_launch_autostart_entry,
    update_xdg_autostart_entry,
    user_autostart_dir,
)


class StartupPageController:
    """Manages the Startup Applications (XDG Autostart) page."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.entries: list[XdgAutostartEntry] = []
        self.filtered_entries: list[XdgAutostartEntry] = []
        self.selected_entry: XdgAutostartEntry | None = None
        self.filter_mode = "all"
        self.search_text = ""
        self._monitor = None
        self._build_ui()
        self._start_monitor()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.new_btn = Gtk.Button(label=self._tr("Yeni Girdi", "New Entry"))
        self.new_btn.get_style_context().add_class("suggested-action")
        self.new_btn.connect("clicked", self._on_new_entry)
        actions.pack_start(self.new_btn, False, False, 0)

        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.connect("clicked", lambda _b: self.reload())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = page_header(
            self._tr("Başlangıç Uygulamaları", "Startup Applications"),
            self._tr(
                "XDG autostart girdilerini yönetin. Sistem genelindeki dosyalar değiştirilmez.",
                "Manage XDG autostart entries. System-wide files are never modified.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_box, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Başlangıç girdisi ara...", "Search startup entries..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, False, False, 0)

        chip_flow = responsive_flowbox(spacing=6, max_per_line=6)
        self.filter_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, tr_lbl, en_lbl in (
            ("all", "Tümü", "All"),
            ("user", "Kullanıcı", "User"),
            ("system", "Sistem", "System"),
            ("studio", "Studio", "Studio"),
            ("issues", "Sorunlu", "Issues"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_lbl, en_lbl))
            btn.get_style_context().add_class("filter-chip")
            if key == "all":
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

        action_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.edit_btn = Gtk.Button(label=self._tr("Düzenle", "Edit"))
        self.edit_btn.connect("clicked", self._on_edit_entry)
        self.remove_btn = Gtk.Button(label=self._tr("Kaldır", "Remove"))
        self.remove_btn.get_style_context().add_class("destructive-action")
        self.remove_btn.connect("clicked", self._on_remove_entry)
        self.test_btn = Gtk.Button(label=self._tr("Test Çalıştır", "Test Launch"))
        self.test_btn.connect("clicked", self._on_test_entry)
        self.sourcedock_btn = Gtk.Button(label=self._tr("SourceDock Ayrıntıları", "SourceDock Details"))
        self.sourcedock_btn.connect("clicked", self._on_open_sourcedock)

        for b in (self.edit_btn, self.remove_btn, self.test_btn, self.sourcedock_btn):
            b.set_sensitive(False)
            action_bar.pack_start(b, False, False, 0)
        self.container.pack_start(action_bar, False, False, 0)

        self.detail_label = Gtk.Label(xalign=0)
        self.detail_label.set_line_wrap(True)
        self.detail_label.get_style_context().add_class("dim-label")
        self.container.pack_start(self.detail_label, False, False, 0)

    def _start_monitor(self) -> None:
        try:
            usr_dir = user_autostart_dir()
            usr_dir.mkdir(parents=True, exist_ok=True)
            gfile = Gio.File.new_for_path(str(usr_dir))
            self._monitor = gfile.monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._monitor.connect("changed", lambda *_args: GLib.idle_add(self.reload))
        except Exception:
            self._monitor = None

    def stop_monitor(self) -> None:
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Başlangıç Uygulamaları", "Startup Applications"),
            self._tr(
                "XDG autostart girdilerini yönetin. Sistem genelindeki dosyalar değiştirilmez.",
                "Manage XDG autostart entries. System-wide files are never modified.",
            ),
        )
        self.new_btn.set_label(self._tr("Yeni Girdi", "New Entry"))
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Başlangıç girdisi ara...", "Search startup entries..."))
        self.edit_btn.set_label(self._tr("Düzenle", "Edit"))
        self.remove_btn.set_label(self._tr("Kaldır", "Remove"))
        self.test_btn.set_label(self._tr("Test Çalıştır", "Test Launch"))
        self.sourcedock_btn.set_label(self._tr("SourceDock Ayrıntıları", "SourceDock Details"))
        self.reload()

    def reload(self) -> bool:
        self.entries = list_xdg_autostart_entries()
        dups = detect_duplicate_autostart_entries(self.entries)
        for child in self.banner_box.get_children():
            self.banner_box.remove(child)
        if dups:
            self.banner_box.pack_start(
                inline_banner(
                    self._tr(
                        f"{len(dups)} olası yinelenen başlangıç grubu tespit edildi. Ayrıntılar için Tanılama sayfasına bakın.",
                        f"{len(dups)} probable duplicate startup group(s) detected. Check Diagnostics for details.",
                    ),
                    role="warning",
                    language=self._lang(),
                ),
                False,
                False,
                0,
            )
            self.banner_box.show_all()
        self._render_list()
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

    def _matches_filter(self, entry: XdgAutostartEntry) -> bool:
        if self.filter_mode == "user" and (entry.is_system or entry.is_studio_managed):
            return False
        if self.filter_mode == "system" and not entry.is_system:
            return False
        if self.filter_mode == "studio" and not entry.is_studio_managed:
            return False
        if self.filter_mode == "issues" and not (entry.issues or entry.broken_symlink):
            return False
        if self.search_text:
            haystack = f"{entry.name} {entry.filename} {entry.exec_cmd} {entry.comment}".casefold()
            if self.search_text not in haystack:
                return False
        return True

    def _render_list(self) -> None:
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.filtered_entries = [e for e in self.entries if self._matches_filter(e)]
        self.selected_entry = None
        self._update_action_buttons()

        if not self.filtered_entries:
            for child in self.empty_holder.get_children():
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Başlangıç girdisi bulunamadı", "No startup entries found"),
                    self._tr("Arama veya filtre ölçütlerini değiştirin.", "Adjust your search or filter criteria."),
                    icon_name="system-run-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.list_stack.set_visible_child_name("empty")
            return

        for entry in self.filtered_entries:
            row = Gtk.ListBoxRow()
            row._autostart_entry = entry  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(10)
            box.set_margin_end(10)

            icon = Gtk.Image.new_from_icon_name(
                resolve_symbolic_icon(entry.icon or "application-x-executable"),
                Gtk.IconSize.LARGE_TOOLBAR,
            )
            box.pack_start(icon, False, False, 0)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title_lbl = Gtk.Label(label=entry.name, xalign=0)
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            text_col.pack_start(title_lbl, False, False, 0)

            scope_tag = (
                "Studio"
                if entry.is_studio_managed
                else (
                    self._tr("Sistem (Override)", "System (Override)")
                    if entry.is_system and entry.has_user_override
                    else (self._tr("Sistem", "System") if entry.is_system else self._tr("Kullanıcı", "User"))
                )
            )
            issue_map = {
                "missing_executable": self._tr("Eksik çalıştırılabilir dosya", "Missing executable"),
                "invalid_working_dir": self._tr("Geçersiz çalışma dizini", "Invalid working dir"),
                "incompatible_condition": self._tr("Masaüstü koşulu", "Desktop condition"),
                "broken_symlink": self._tr("Bozuk sembolik bağlantı", "Broken symlink"),
            }
            state_lbl = self._tr("Etkin", "Enabled") if entry.enabled else self._tr("Devre Dışı", "Disabled")
            issue_tag = (
                f" • ⚠ {', '.join(issue_map.get(i, i) for i in entry.issues)}"
                if entry.issues
                else ""
            )
            sub_lbl = Gtk.Label(label=f"[{scope_tag}] {state_lbl}{issue_tag}", xalign=0)
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("dim-label")
            text_col.pack_start(sub_lbl, False, False, 0)
            box.pack_start(text_col, True, True, 0)

            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.set_active(entry.enabled)
            switch.set_sensitive(not entry.broken_symlink)
            switch.get_accessible().set_name(f"{entry.name} autostart")
            switch.connect("state-set", self._on_switch_state_set, entry)
            box.pack_end(switch, False, False, 0)

            row.add(box)
            self.listbox.add(row)

        self.listbox.show_all()
        self.list_stack.set_visible_child_name("list")

    def _on_switch_state_set(self, switch: Gtk.Switch, desired_state: bool, entry: XdgAutostartEntry) -> bool:
        try:
            if entry.is_studio_managed:
                if entry.filename == "zorin-desktop-studio-autoload.desktop":
                    self.window.autostart.enable() if desired_state else self.window.autostart.disable()
                else:
                    self.window.watcher_autostart.enable() if desired_state else self.window.watcher_autostart.disable()
            else:
                set_xdg_autostart_enabled(entry, desired_state)
            self.history_store.record(
                category="autostart",
                action="enable" if desired_state else "disable",
                target=entry.filename,
                status="success",
            )
            switch.set_state(desired_state)
            GLib.idle_add(self.reload)
        except Exception as exc:
            self.history_store.record(
                category="autostart",
                action="enable" if desired_state else "disable",
                target=entry.filename,
                status="error",
                detail=str(exc),
            )
            switch.set_state(not desired_state)
        return True

    def _on_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_entry = getattr(row, "_autostart_entry", None) if row is not None else None
        self._update_action_buttons()

    def _associated_app(self, entry: XdgAutostartEntry | None):
        if entry is None:
            return None
        stem = entry.filename.removesuffix(".desktop").casefold()
        for app in getattr(self.window, "applications", []):
            app_desk = Path(app.desktop_file).name.removesuffix(".desktop").casefold() if app.desktop_file else ""
            if app_desk and app_desk == stem:
                return app
            if app.name.casefold() == entry.name.casefold():
                return app
        return None

    def _update_action_buttons(self) -> None:
        entry = self.selected_entry
        if entry is None:
            for b in (self.edit_btn, self.remove_btn, self.test_btn, self.sourcedock_btn):
                b.set_sensitive(False)
            self.detail_label.set_text("")
            return

        editable = not entry.is_studio_managed and not entry.broken_symlink
        self.edit_btn.set_sensitive(editable)
        self.remove_btn.set_sensitive(not entry.is_studio_managed and (not entry.is_system or entry.has_user_override))
        self.test_btn.set_sensitive(not entry.broken_symlink and bool(entry.exec_cmd))
        app = self._associated_app(entry)
        self.sourcedock_btn.set_sensitive(app is not None)
        self.detail_label.set_text(
            f"{entry.path}  •  Exec: {entry.exec_cmd or '—'}"
            + (f"  •  Path: {entry.working_dir}" if entry.working_dir else "")
        )

    def _on_new_entry(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=self._tr("Yeni Başlangıç Girdisi", "New Startup Entry"),
            transient_for=self.window,
            modal=True,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Oluştur", "Create"), Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_margin_top(12)
        grid.set_margin_bottom(12)
        grid.set_margin_start(12)
        grid.set_margin_end(12)
        name_e = Gtk.Entry()
        exec_e = Gtk.Entry()
        comment_e = Gtk.Entry()
        wd_e = Gtk.Entry()
        for idx, (lbl, widget) in enumerate(
            (
                (self._tr("Ad", "Name"), name_e),
                (self._tr("Komut (Exec)", "Command (Exec)"), exec_e),
                (self._tr("Açıklama", "Comment"), comment_e),
                (self._tr("Çalışma Dizini", "Working Dir"), wd_e),
            )
        ):
            grid.attach(Gtk.Label(label=lbl, xalign=0), 0, idx, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, idx, 1, 1)
        dialog.get_content_area().add(grid)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            try:
                created = create_xdg_autostart_entry(
                    name_e.get_text(),
                    exec_e.get_text(),
                    comment=comment_e.get_text(),
                    working_dir=wd_e.get_text(),
                )
                self.history_store.record(
                    category="autostart", action="create", target=created.name, status="success"
                )
                self.reload()
            except Exception as exc:
                self.history_store.record(
                    category="autostart", action="create", target=name_e.get_text(), status="error", detail=str(exc)
                )
        dialog.destroy()

    def _on_edit_entry(self, _btn: Gtk.Button) -> None:
        entry = self.selected_entry
        if entry is None or entry.is_studio_managed:
            return
        dialog = Gtk.Dialog(
            title=self._tr("Girdiyi Düzenle", "Edit Entry"),
            transient_for=self.window,
            modal=True,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_margin_top(12)
        grid.set_margin_bottom(12)
        grid.set_margin_start(12)
        grid.set_margin_end(12)
        name_e = Gtk.Entry(text=entry.name)
        exec_e = Gtk.Entry(text=entry.exec_cmd)
        comment_e = Gtk.Entry(text=entry.comment)
        wd_e = Gtk.Entry(text=entry.working_dir)
        for idx, (lbl, widget) in enumerate(
            (
                (self._tr("Ad", "Name"), name_e),
                (self._tr("Komut (Exec)", "Command (Exec)"), exec_e),
                (self._tr("Açıklama", "Comment"), comment_e),
                (self._tr("Çalışma Dizini", "Working Dir"), wd_e),
            )
        ):
            grid.attach(Gtk.Label(label=lbl, xalign=0), 0, idx, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, idx, 1, 1)
        dialog.get_content_area().add(grid)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            try:
                update_xdg_autostart_entry(
                    entry,
                    name=name_e.get_text(),
                    exec_cmd=exec_e.get_text(),
                    comment=comment_e.get_text(),
                    working_dir=wd_e.get_text(),
                )
                self.history_store.record(
                    category="autostart", action="update", target=entry.filename, status="success"
                )
                self.reload()
            except Exception as exc:
                self.history_store.record(
                    category="autostart", action="update", target=entry.filename, status="error", detail=str(exc)
                )
        dialog.destroy()

    def _on_remove_entry(self, _btn: Gtk.Button) -> None:
        entry = self.selected_entry
        if entry is None:
            return
        confirm = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr(f"{entry.name} kaldırılsın mı?", f"Remove {entry.name}?"),
        )
        resp = confirm.run()
        confirm.destroy()
        if resp != Gtk.ResponseType.YES:
            return
        try:
            remove_user_xdg_autostart_entry(entry)
            self.history_store.record(
                category="autostart", action="remove", target=entry.filename, status="success"
            )
            self.reload()
        except Exception as exc:
            self.history_store.record(
                category="autostart", action="remove", target=entry.filename, status="error", detail=str(exc)
            )

    def _on_test_entry(self, _btn: Gtk.Button) -> None:
        entry = self.selected_entry
        if entry is None:
            return
        confirm = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr(
                f"Test çalıştırması onaylansın mı?\nKomut: {entry.exec_cmd}",
                f"Confirm test launch?\nCommand: {entry.exec_cmd}",
            ),
        )
        resp = confirm.run()
        confirm.destroy()
        if resp != Gtk.ResponseType.YES:
            return
        try:
            test_launch_autostart_entry(entry)
            self.history_store.record(
                category="autostart", action="test_launch", target=entry.filename, status="success"
            )
        except Exception as exc:
            self.history_store.record(
                category="autostart", action="test_launch", target=entry.filename, status="error", detail=str(exc)
            )

    def _on_open_sourcedock(self, _btn: Gtk.Button) -> None:
        app = self._associated_app(self.selected_entry)
        if app is not None:
            open_in_sourcedock_details(app)
