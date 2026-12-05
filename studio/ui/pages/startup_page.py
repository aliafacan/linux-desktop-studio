"""Redesigned XDG Autostart Manager page (Faz 6.3)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

from pathlib import Path
import subprocess
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, inline_banner, resolve_symbolic_icon

from studio.core.app_inventory import desktop_id_for_app
from studio.core.history import ActionHistoryStore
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
from studio.ui.components import responsive_flowbox, status_badge
from studio.ui.presentation import (
    ContextActionMenu,
    ManagementColumn,
    ManagementList,
    OverflowMenuButton,
    bind_row_context_menu,
    copy_to_clipboard,
)


def localize_autostart_issue(code: str, lang: str = "tr") -> tuple[str, str]:
    """Return (localized_label, badge_role) for an internal autostart issue code."""
    tr = lang == "tr"
    mapping = {
        "missing_executable": (
            "Çalıştırılabilir dosya bulunamadı" if tr else "Executable not found",
            "danger",
        ),
        "invalid_working_dir": (
            "Geçersiz çalışma dizini" if tr else "Invalid working directory",
            "warning",
        ),
        "incompatible_condition": (
            "Koşullu masaüstü kuralı" if tr else "Desktop condition rule",
            "info",
        ),
        "broken_symlink": (
            "Bozuk sembolik bağlantı" if tr else "Broken symbolic link",
            "danger",
        ),
    }
    return mapping.get(code, (code, "warning"))


def is_blocking_issue(entry: XdgAutostartEntry) -> bool:
    """OnlyShowIn/NotShowIn conditions alone are informational, not automatic failures."""
    if entry.broken_symlink:
        return True
    return any(code != "incompatible_condition" for code in entry.issues)


class StartupPageController:
    """Manages the Startup Applications (XDG Autostart) page."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.entries: list[XdgAutostartEntry] = []
        self.filtered_entries: list[XdgAutostartEntry] = []
        self.selected_entry: XdgAutostartEntry | None = None
        self._sort_key: str | None = None
        self._sort_descending = False
        self._inventory_waiting = False
        self.filter_mode = "all"
        self.search_text = ""
        self._has_loaded = False
        self._monitor = None
        self._build_ui()
        self._start_monitor()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        self.new_btn = Gtk.Button(label=self._tr("Yeni Başlangıç Girdisi", "New Startup Entry"))
        self.new_btn.get_style_context().add_class("suggested-action")
        self.new_btn.connect("clicked", self._on_new_entry)
        actions.pack_start(self.new_btn, False, False, 0)

        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Başlangıç Uygulamaları", "Startup Applications"),
            self._tr(
                "Oturum açtığınızda hangi uygulamaların başlayacağını seçin.",
                "Choose which apps start when you sign in.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.summary_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.summary_label = Gtk.Label(xalign=0, wrap=True)
        self.summary_label.get_style_context().add_class("dim-label")
        self.summary_row.pack_start(self.summary_label, True, True, 0)
        self.container.pack_start(self.summary_row, False, False, 0)
        self._render_summary()

        self.banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_box, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.filter_toolbar = toolbar
        toolbar.get_style_context().add_class("ds-surface")
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Başlangıç girdisi ara...", "Search startup entries..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, True, True, 0)

        self.filter_combo = Gtk.ComboBoxText()
        self._filter_items = (
            ("all", "Tümü", "All"),
            ("user", "Kullanıcı", "User"),
            ("system", "Sistem", "System"),
            ("enabled", "Etkin", "Enabled"),
            ("disabled", "Devre Dışı", "Disabled"),
            ("issues", "Sorunlu", "Issues"),
            ("studio", "Studio", "Studio"),
        )
        for key, tr_lbl, en_lbl in self._filter_items:
            self.filter_combo.append(key, self._tr(tr_lbl, en_lbl))
        self.filter_combo.set_active_id("all")
        self.filter_combo.connect("changed", self._on_filter_combo_changed)
        toolbar.pack_start(self.filter_combo, False, False, 0)
        self.filter_buttons: dict[str, Gtk.ToggleButton] = {}
        self.container.pack_start(toolbar, False, False, 0)
        self.container.connect(
            "size-allocate",
            lambda _w, alloc: toolbar.set_orientation(
                Gtk.Orientation.HORIZONTAL if (alloc and alloc.width >= 700) else Gtk.Orientation.VERTICAL
            ),
        )

        self.list_stack = Gtk.Stack()
        self.list_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.list_stack.set_vexpand(True)
        self.container.pack_start(self.list_stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(170)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.get_style_context().add_class("ds-surface")
        self.listbox.connect("row-selected", self._on_row_selected)
        self.listbox.connect("row-activated", self._on_row_activated)
        self._context_menu = ContextActionMenu(self.listbox)
        bind_row_context_menu(
            self.listbox,
            self._context_menu,
            lambda r: self._startup_context_items(getattr(r, "_entry", None))
            if getattr(r, "_entry", None) is not None
            else [],
        )
        self.management_list = ManagementList(
            (
                ManagementColumn(self._tr("Başlangıç girdisi", "Startup entry"), 0, True),
                ManagementColumn(self._tr("Kapsam", "Scope"), 92, False, False),
                ManagementColumn(self._tr("Durum", "Status"), 110, False, False),
                ManagementColumn(self._tr("Etkin", "Enabled"), 70, False, False),
                ManagementColumn(self._tr("İşlemler", "Actions"), 52, False, False),
            ),
            self.listbox,
        )
        scroller.add(self.management_list)
        self.management_list.set_sort_handler(self._on_sort)
        self.list_stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_stack.add_named(self.empty_holder, "empty")

        # Selected entry detail card (hidden until selected on wide windows)
        self.detail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.detail_card.get_style_context().add_class("ds-surface")
        self.detail_card.get_style_context().add_class("ds-surface")
        self.detail_card.set_no_show_all(True)
        self.detail_card.set_visible(False)

        self.detail_title = Gtk.Label(xalign=0)
        self.detail_title.get_style_context().add_class("ds-section-title")
        self.detail_card.pack_start(self.detail_title, False, False, 0)

        self.detail_meta = Gtk.Label(xalign=0)
        self.detail_meta.set_line_wrap(True)
        self.detail_meta.set_selectable(True)
        self.detail_meta.get_style_context().add_class("dim-label")
        self.detail_card.pack_start(self.detail_meta, False, False, 0)

        self.detail_warnings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.detail_card.pack_start(self.detail_warnings_box, False, False, 0)

        detail_actions = responsive_flowbox(spacing=8, max_per_line=5)
        self.edit_btn = Gtk.Button(label=self._tr("Düzenle", "Edit"))
        self.edit_btn.connect("clicked", self._on_edit_entry)
        detail_actions.add(self.edit_btn)

        self.test_btn = Gtk.Button(label=self._tr("Test Çalıştır", "Test Launch"))
        self.test_btn.connect("clicked", self._on_test_entry)
        detail_actions.add(self.test_btn)

        self.open_file_btn = Gtk.Button(label=self._tr("Dosyayı Aç", "Open File"))
        self.open_file_btn.connect("clicked", self._on_open_file)
        detail_actions.add(self.open_file_btn)

        self.sourcedock_btn = Gtk.Button(label=self._tr("SourceDock Ayrıntıları", "SourceDock Details"))
        self.sourcedock_btn.connect("clicked", self._on_open_sourcedock)
        detail_actions.add(self.sourcedock_btn)

        self.remove_btn = Gtk.Button(label=self._tr("Kaldır", "Remove"))
        self.remove_btn.get_style_context().add_class("destructive-action")
        self.remove_btn.connect("clicked", self._on_remove_entry)
        detail_actions.add(self.remove_btn)

        self.detail_card.pack_start(detail_actions, False, False, 0)
        self.container.pack_start(self.detail_card, False, False, 0)

    def _start_monitor(self) -> None:
        try:
            d = user_autostart_dir()
            d.mkdir(parents=True, exist_ok=True)
            gfile = Gio.File.new_for_path(str(d))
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
                "Oturum açtığınızda hangi uygulamaların başlayacağını seçin.",
                "Choose which apps start when you sign in.",
            ),
        )
        self.new_btn.set_label(self._tr("Yeni Başlangıç Girdisi", "New Startup Entry"))
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Başlangıç girdisi ara...", "Search startup entries..."))
        self.edit_btn.set_label(self._tr("Düzenle", "Edit"))
        self.test_btn.set_label(self._tr("Test Çalıştır", "Test Launch"))
        self.open_file_btn.set_label(self._tr("Dosyayı Aç", "Open File"))
        self.sourcedock_btn.set_label(self._tr("SourceDock Ayrıntıları", "SourceDock Details"))
        self.remove_btn.set_label(self._tr("Kaldır", "Remove"))
        active_id = self.filter_combo.get_active_id() or self.filter_mode
        self.filter_combo.handler_block_by_func(self._on_filter_combo_changed)
        self.filter_combo.remove_all()
        for key, tr_l, en_l in self._filter_items:
            self.filter_combo.append(key, self._tr(tr_l, en_l))
        self.filter_combo.set_active_id(active_id)
        self.filter_combo.handler_unblock_by_func(self._on_filter_combo_changed)
        if self._has_loaded:
            self._render_notice()
            self._render_list()
        else:
            self.reload()

    def reload(self) -> bool:
        self.entries = list_xdg_autostart_entries()
        self._has_loaded = True
        self._render_notice()
        self._render_list()
        return False

    def _render_summary(self) -> None:
        if not self._has_loaded:
            self.summary_label.set_text("—")
            return
        enabled = sum(entry.enabled for entry in self.entries)
        problems = sum(is_blocking_issue(entry) for entry in self.entries)
        self.summary_label.set_text(self._tr(
            f"{enabled} etkin · {len(self.entries) - enabled} devre dışı · {problems} sorunlu",
            f"{enabled} enabled · {len(self.entries) - enabled} disabled · {problems} with issues",
        ))

    def _render_notice(self) -> None:
        self._render_summary()
        dups = detect_duplicate_autostart_entries(self.entries)
        for child in list(self.banner_box.get_children()):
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

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().casefold()
        self._render_list()

    def _on_filter_combo_changed(self, combo: Gtk.ComboBoxText) -> None:
        key = combo.get_active_id() or "all"
        if key != self.filter_mode:
            self.filter_mode = key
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
        if self.filter_mode == "enabled" and not entry.enabled:
            return False
        if self.filter_mode == "disabled" and entry.enabled:
            return False
        if self.filter_mode == "studio" and not entry.is_studio_managed:
            return False
        if self.filter_mode == "issues" and not is_blocking_issue(entry):
            return False
        if self.search_text:
            haystack = f"{entry.name} {entry.filename} {entry.comment}".casefold()
            if self.search_text not in haystack:
                return False
        return True

    def _build_entry_icon(self, icon_name: str) -> Gtk.Image:
        size = 32
        if icon_name:
            if Path(icon_name).is_file():
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_name, size, size, True)
                    return Gtk.Image.new_from_pixbuf(pb)
                except Exception:
                    pass
            theme = Gtk.IconTheme.get_default()
            if theme is not None and theme.has_icon(icon_name):
                img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DND)
                img.set_pixel_size(size)
                return img
        img = Gtk.Image.new_from_icon_name(
            resolve_symbolic_icon(icon_name or "application-x-executable"),
            Gtk.IconSize.DND,
        )
        img.set_pixel_size(size)
        return img

    def _scope_label(self, entry: XdgAutostartEntry) -> str:
        if entry.is_studio_managed:
            return self._tr("Studio Yönetimli", "Studio Managed")
        if entry.is_system and entry.has_user_override:
            return self._tr("Sistem (Kullanıcı Ayarı)", "System (User Override)")
        if entry.is_system:
            return self._tr("Sistem", "System")
        return self._tr("Kullanıcı", "User")

    def _runtime_match(self, entry: XdgAutostartEntry) -> tuple[str, str]:
        """Verify runtime status against loaded user systemd units when possible."""
        stem = entry.filename.removesuffix(".desktop").casefold()
        svc_page = getattr(self.window, "services_page", None)
        for unit in getattr(svc_page, "user_units", []):
            unit_stem = unit.name.removesuffix(".service").casefold()
            if unit_stem == stem or stem in unit_stem:
                if unit.active_state == "active":
                    return self._tr("Çalışıyor (Yüksek Güven)", "Running (High Confidence)"), "success"
                if unit.active_state == "failed":
                    return self._tr("Başarısız", "Failed"), "danger"
                return self._tr("Etkin Değil", "Inactive"), "neutral"
        return self._tr("Doğrulanamadı", "Not Verified"), "neutral"

    def _render_list(self) -> None:
        ensure_inventory = getattr(self.window, "ensure_applications_loaded_async", None)
        if ensure_inventory is not None and not getattr(self.window, "_applications_loaded", False) and not self._inventory_waiting:
            self._inventory_waiting = True
            ensure_inventory(self._on_inventory_ready)
        selected_filename = self.selected_entry.filename if self.selected_entry is not None else None
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)
        self.filtered_entries = [e for e in self.entries if self._matches_filter(e)]
        if self._sort_key is not None:
            self.filtered_entries.sort(key=lambda entry: str(getattr(entry, self._sort_key, "")).casefold(), reverse=self._sort_descending)
        self.detail_card.set_visible(False)

        if not self.filtered_entries:
            for child in list(self.empty_holder.get_children()):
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

        selected_row = None
        for entry in self.filtered_entries:
            row = Gtk.ListBoxRow()
            row._autostart_entry = entry  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

            box.pack_start(self._build_entry_icon(entry.icon), False, False, 0)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title_lbl = Gtk.Label(label=entry.name, xalign=0)
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            text_col.pack_start(title_lbl, False, False, 0)

            sub_lbl = Gtk.Label(label=entry.comment or entry.filename, xalign=0)
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("dim-label")
            text_col.pack_start(sub_lbl, False, False, 0)
            box.pack_start(text_col, True, True, 0)

            scope_badge = status_badge(self._scope_label(entry), "neutral")
            scope_badge.set_valign(Gtk.Align.CENTER)
            box.pack_start(ManagementList.cell(scope_badge, 92), False, False, 0)

            warning_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            warning_slot.set_size_request(110, -1)
            warning_slot.set_valign(Gtk.Align.CENTER)
            if is_blocking_issue(entry):
                code = "broken_symlink" if entry.broken_symlink else entry.issues[0]
                label, _role = localize_autostart_issue(code, self._lang())
                warning = Gtk.Image.new_from_icon_name("dialog-warning-symbolic", Gtk.IconSize.MENU)
                warning.set_tooltip_text(label)
                warning.get_accessible().set_name(label)
                warning_slot.pack_start(warning, True, False, 0)

            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.set_active(entry.enabled)
            switch.set_sensitive(not entry.broken_symlink)
            switch.get_accessible().set_name(self._tr(
                f"{entry.name} için otomatik başlatma", f"Start {entry.name} at sign-in",
            ))
            switch.connect("state-set", self._on_switch_state_set, entry)

            menu_btn = OverflowMenuButton(
                self._startup_context_items(entry),
                tooltip=self._tr("Girdi işlemleri", "Entry actions"),
                accessible_name=self._tr(f"{entry.name} işlemleri", f"Actions for {entry.name}"),
            )

            box.pack_start(warning_slot, False, False, 0)
            box.pack_start(ManagementList.cell(switch, 70), False, False, 0)
            box.pack_start(ManagementList.cell(menu_btn, 52), False, False, 0)

            row.add(box)
            self.listbox.add(row)
            if entry.filename == selected_filename:
                selected_row = row

        self.listbox.show_all()
        if selected_row is not None:
            self.listbox.select_row(selected_row)
        self.list_stack.set_visible_child_name("list")

    def _on_inventory_ready(self) -> bool:
        self._inventory_waiting = False
        self._render_list()
        return False

    def _on_sort(self, index: int, descending: bool) -> None:
        self._sort_key = ("name", "scope", "enabled", "enabled", "name")[index]
        self._sort_descending = descending
        self._render_list()

    def _on_row_menu_clicked(self, btn: Gtk.Button, entry: XdgAutostartEntry) -> None:
        self.selected_entry = entry
        menu = Gtk.Menu()
        items = [
            (self._tr("Düzenle", "Edit"), lambda _m: self._on_edit_entry(btn), not entry.is_studio_managed and not entry.broken_symlink),
            (self._tr("Test Çalıştır", "Test Launch"), lambda _m: self._on_test_entry(btn), bool(entry.exec_cmd) and not entry.broken_symlink),
            (self._tr("Dosyayı Aç", "Open File"), lambda _m: self._on_open_file(btn), entry.path.exists()),
            (self._tr("Uygulama Ayrıntıları", "App Details"), lambda _m: self._on_open_sourcedock(btn), self._associated_app(entry) is not None),
            (self._tr("Kaldır", "Remove"), lambda _m: self._on_remove_entry(btn), not entry.is_studio_managed and (not entry.is_system or entry.has_user_override)),
        ]
        for label, cb, enabled in items:
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(enabled)
            mi.connect("activate", cb)
            menu.append(mi)
        menu.show_all()
        menu.popup_at_widget(btn, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)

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
            self._show_error_banner(str(exc))
        return True

    def _show_error_banner(self, detail: str) -> None:
        friendly = detail
        if self._lang() == "tr":
            friendly = (
                friendly.replace("Permission denied", "Erişim reddedildi")
                .replace("No such file or directory", "Dosya veya dizin bulunamadı")
            )
        for child in list(self.banner_box.get_children()):
            self.banner_box.remove(child)
        self.banner_box.pack_start(
            inline_banner(
                self._tr(
                    f"Başlangıç girdisi güncellenemedi: {friendly}",
                    f"Failed to update startup entry: {friendly}",
                ),
                role="error",
                language=self._lang(),
            ),
            False,
            False,
            0,
        )
        self.banner_box.show_all()

    def _is_narrow_window(self) -> bool:
        get_size = getattr(self.window, "get_size", None)
        if callable(get_size):
            try:
                return int(get_size()[0]) < 1000
            except Exception:
                return False
        return False

    def _on_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_entry = getattr(row, "_autostart_entry", None) if row is not None else None
        if self.selected_entry is None:
            self.detail_card.set_visible(False)
            return
        if self._is_narrow_window():
            self.detail_card.set_visible(False)
            self._show_detail_dialog(self.selected_entry)
            return
        self._render_detail_panel()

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

    def _entry_detail_text(self, entry: XdgAutostartEntry) -> str:
        rt_text, _ = self._runtime_match(entry)
        conds = []
        if entry.only_show_in:
            conds.append(f"OnlyShowIn={','.join(entry.only_show_in)}")
        if entry.not_show_in:
            conds.append(f"NotShowIn={','.join(entry.not_show_in)}")
        cond_str = ", ".join(conds) if conds else self._tr("Koşul yok", "None")
        return (
            f"{self._tr('Başlangıç Dosyası', 'Startup File')}: {entry.path}\n"
            f"{self._tr('Komut (Exec)', 'Command (Exec)')}: {entry.exec_cmd or '—'}\n"
            f"{self._tr('Çalışma Dizini', 'Working Dir')}: {entry.working_dir or '—'}\n"
            f"{self._tr('Başlangıç Koşulları', 'Conditions')}: {cond_str}\n"
            f"{self._tr('Kapsam / Override', 'Scope / Override')}: {self._scope_label(entry)}\n"
            f"{self._tr('Çalışma Durumu', 'Runtime Status')}: {rt_text}"
        )

    def _render_detail_panel(self) -> None:
        entry = self.selected_entry
        if entry is None:
            self.detail_card.set_visible(False)
            return
        self.detail_title.set_text(entry.name)
        self.detail_meta.set_text(self._entry_detail_text(entry))

        for child in list(self.detail_warnings_box.get_children()):
            self.detail_warnings_box.remove(child)
        for code in entry.issues:
            lbl, role = localize_autostart_issue(code, self._lang())
            self.detail_warnings_box.pack_start(
                inline_banner(lbl, role="warning" if role != "info" else "info", language=self._lang()),
                False,
                False,
                0,
            )

        mutable = not entry.is_studio_managed
        self.edit_btn.set_sensitive(mutable and not entry.broken_symlink)
        self.remove_btn.set_sensitive(mutable and (not entry.is_system or entry.has_user_override))
        self.test_btn.set_sensitive(bool(entry.exec_cmd) and not entry.broken_symlink)
        self.open_file_btn.set_sensitive(entry.path.exists())
        self.sourcedock_btn.set_sensitive(self._associated_app(entry) is not None)
        self.detail_card.set_visible(False)

    def _startup_context_items(self, entry: XdgAutostartEntry | None) -> list[tuple]:
        if entry is None:
            return []
        can_edit = not entry.is_studio_managed and not entry.broken_symlink
        can_remove = not entry.is_studio_managed and (not entry.is_system or entry.has_user_override)
        items: list[tuple] = [
            (
                self._tr("Düzenle", "Edit"),
                lambda e=entry: (setattr(self, "selected_entry", e), self._on_edit_entry(self.listbox)),
                can_edit,
                False,
                "document-edit-symbolic",
            ),
            (
                self._tr("Devre Dışı Bırak", "Disable") if entry.enabled else self._tr("Etkinleştir", "Enable"),
                lambda e=entry: self._toggle_entry_from_menu(e),
                not entry.broken_symlink,
                False,
                "media-playback-pause-symbolic" if entry.enabled else "media-playback-start-symbolic",
            ),
            (
                self._tr("Test Çalıştır", "Test Launch"),
                lambda e=entry: (setattr(self, "selected_entry", e), self._on_test_entry(self.listbox)),
                bool(entry.exec_cmd) and not entry.broken_symlink,
                False,
                "system-run-symbolic",
            ),
            (
                self._tr("Dosyayı Aç", "Open File"),
                lambda e=entry: (setattr(self, "selected_entry", e), self._on_open_file(self.listbox)),
                entry.path.exists(),
                False,
                "document-open-symbolic",
            ),
            (
                self._tr("Uygulama Ayrıntıları", "App Details"),
                lambda e=entry: (setattr(self, "selected_entry", e), self._on_open_sourcedock(self.listbox)),
                self._associated_app(entry) is not None,
                False,
                "system-software-install-symbolic",
            ),
            (
                self._tr("Teknik Ayrıntılar", "Technical Details"),
                lambda e=entry: self._open_entry_details_dialog(e),
                True,
                False,
                "dialog-information-symbolic",
            ),
            (
                self._tr("Komutu Kopyala", "Copy Command"),
                lambda e=entry: copy_to_clipboard(self.listbox, e.exec_cmd),
                bool(entry.exec_cmd),
                False,
                "edit-copy-symbolic",
            ),
            ("---", lambda: None, True, False),
            (
                self._tr("Kaldır", "Remove"),
                lambda e=entry: (setattr(self, "selected_entry", e), self._on_remove_entry(self.listbox)),
                can_remove,
                True,
                "user-trash-symbolic",
            ),
        ]
        return items

    def _toggle_entry_from_menu(self, entry: XdgAutostartEntry) -> None:
        for row in self.listbox.get_children():
            if getattr(row, "_entry", None) is entry:
                for box in row.get_children():
                    if isinstance(box, Gtk.Box):
                        for child in box.get_children():
                            if isinstance(child, Gtk.Switch):
                                child.set_active(not entry.enabled)
                                return

    def _on_row_activated(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        entry = getattr(row, "_entry", None)
        if entry is not None:
            self._open_entry_details_dialog(entry)

    def _open_entry_details_dialog(self, entry: XdgAutostartEntry) -> None:
        dlg = Gtk.Dialog(
            title=entry.name,
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(500, 280)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        for k, v in (
            (self._tr("Kapsam", "Scope"), self._scope_label(entry)),
            (self._tr("Durum", "Status"), self._tr("Etkin", "Enabled") if entry.enabled else self._tr("Devre dışı", "Disabled")),
            (self._tr("Başlangıç Dosyası", "Desktop File"), str(entry.path)),
            ("Exec", entry.exec_cmd or "—"),
            (self._tr("Kullanıcı Override", "User Override"), self._tr("Evet", "Yes") if entry.has_user_override else self._tr("Hayır", "No")),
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

    def _show_detail_dialog(self, entry: XdgAutostartEntry) -> None:
        dialog = Gtk.Dialog(
            title=entry.name,
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dialog.set_default_size(480, 320)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)
        lbl = Gtk.Label(label=self._entry_detail_text(entry), xalign=0)
        lbl.set_line_wrap(True)
        lbl.set_selectable(True)
        box.pack_start(lbl, True, True, 0)
        dialog.get_content_area().add(box)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _on_open_file(self, _btn: Gtk.Button) -> None:
        if self.selected_entry is not None and self.selected_entry.path.exists():
            subprocess.Popen(
                ["xdg-open", str(self.selected_entry.path.parent)],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _on_new_entry(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=self._tr("Yeni Başlangıç Girdisi", "New Startup Entry"),
            transient_for=self.window,
            modal=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Oluştur", "Create"), Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_margin_top(14)
        grid.set_margin_bottom(14)
        grid.set_margin_start(16)
        grid.set_margin_end(16)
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
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        grid = Gtk.Grid(column_spacing=10, row_spacing=10)
        grid.set_margin_top(14)
        grid.set_margin_bottom(14)
        grid.set_margin_start(16)
        grid.set_margin_end(16)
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
        confirm.get_style_context().add_class("kit-window")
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
        confirm.get_style_context().add_class("kit-window")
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
            self.window.request_sourcedock("details", desktop_id_for_app(app))
