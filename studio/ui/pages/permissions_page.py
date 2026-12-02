"""Flatpak Application Permissions page controller (Section 8)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # type: ignore

from zorin_ui.gtk3 import inline_banner

from studio.core.history import ActionHistoryStore
from studio.permissions.flatpak import (
    apply_user_override,
    get_app_permissions,
    list_flatpak_apps,
    preview_override_change,
    reset_user_overrides,
)
from studio.permissions.models import FlatpakAppEntry, FlatpakPermissionsSnapshot
from studio.ui.components import detail_panel, information_row, settings_group, status_badge
from studio.ui.presentation import EmptyState, StudioPageHeader


class PermissionsPageController:
    """GTK3 controller for Flatpak permission inspection and safe user overrides."""

    def __init__(
        self,
        window,
        container: Gtk.Box,
        history_store: ActionHistoryStore,
        initial_app_id: str = "",
    ) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.pending_app_id = initial_app_id
        self.apps: list[FlatpakAppEntry] = []
        self.selected_app: FlatpakAppEntry | None = None
        self.selected_snapshot: FlatpakPermissionsSnapshot | None = None
        self.scope_filter = "all"
        self.search_text = ""
        self._has_loaded = False
        self._busy = False
        self._destroyed = False
        self._draft_app_id: str | None = None
        self._draft_category: Gtk.ComboBoxText | None = None
        self._draft_value: Gtk.Entry | None = None
        self._manifest: Gtk.Expander | None = None
        self._pending_retry_count = 0
        self._pending_retry_source = 0
        self._pending_apps: list[FlatpakAppEntry] | None = None
        self._pending_snapshot: FlatpakPermissionsSnapshot | None = None
        self._build_ui()
        if self.pending_app_id:
            # A deep link can be constructed before the shell's map signal
            # starts the first provider scan.  Keep a short, bounded retry
            # window so the selected app is never lost to that race.
            self._pending_retry_source = GLib.timeout_add(100, self._retry_pending_deep_link)

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def cleanup(self) -> None:
        self._destroyed = True
        if self._pending_retry_source:
            GLib.source_remove(self._pending_retry_source)
            self._pending_retry_source = 0

    def _retry_pending_deep_link(self) -> bool:
        if self._destroyed or not self.pending_app_id or self.selected_snapshot is not None:
            self._pending_retry_source = 0
            return False
        self._pending_retry_count += 1
        if self._pending_apps is not None:
            apps = self._pending_apps
            self._pending_apps = None
            self._on_apps_loaded(apps)
            if self.selected_snapshot is not None:
                self._pending_retry_source = 0
                return False
        if self._pending_snapshot is not None:
            snap = self._pending_snapshot
            self._pending_snapshot = None
            self._on_permissions_loaded(snap)
            if self.selected_snapshot is not None:
                self._pending_retry_source = 0
                return False
        if not self._busy and not self._has_loaded:
            self.reload_async()
        elif self._has_loaded and self.pending_app_id and self.selected_snapshot is None:
            # A row-selected callback can race the first inventory render.
            # Re-request the pending snapshot until the deep link is settled;
            # the provider call is read-only and the retry window is bounded.
            self._load_permissions_async(self.pending_app_id)
        if self._pending_retry_count >= 30:
            self._pending_retry_source = 0
            return False
        return True

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async(force=True))
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Flatpak Uygulama İzinleri", "Flatpak Application Permissions"),
            self._tr(
                "Kurulu Flatpak uygulamalarının izinlerini inceleyin ve kullanıcı izinlerini düzenleyin.",
                "Safely inspect manifest permissions and manage user-scope Flatpak overrides.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_slot, False, False, 0)

        split = self.split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        split.set_vexpand(True)
        self.responsive = Gtk.Stack()
        self.responsive.set_homogeneous(False)
        self.responsive.set_vhomogeneous(False)
        self.container.pack_start(self.responsive, True, True, 0)
        wide_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        wide_box.pack_start(split, True, True, 0)
        self.responsive.add_named(wide_box, "wide")
        self.mobile_stack = Gtk.Stack()
        self.mobile_stack.set_homogeneous(False)
        self.mobile_stack.set_vhomogeneous(False)
        self.mobile_list_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.mobile_detail_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.mobile_detail_scroll = Gtk.ScrolledWindow()
        self.mobile_detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.mobile_detail_scroll.set_min_content_height(1)
        self.mobile_back = Gtk.Button(
            label=self._tr("Uygulama listesine dön", "Back to applications"),
            image=Gtk.Image.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON),
        )
        self.mobile_back.set_halign(Gtk.Align.START)
        self.mobile_back.connect("clicked", lambda _button: self.mobile_stack.set_visible_child_name("list"))
        self.mobile_detail_page.pack_start(self.mobile_back, False, False, 0)
        self.mobile_detail_page.pack_start(self.mobile_detail_scroll, True, True, 0)
        self.mobile_stack.add_named(self.mobile_list_page, "list")
        self.mobile_stack.add_named(self.mobile_detail_page, "detail")
        self.responsive.add_named(self.mobile_stack, "mobile")

        # Left pane: apps list
        left = self.app_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_size_request(280, -1)
        left.get_style_context().add_class("ds-surface")
        left.set_margin_end(4)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Flatpak uygulaması ara...", "Search Flatpak app..."))
        self.search_entry.connect("search-changed", self._on_search_changed)
        left.pack_start(self.search_entry, False, False, 0)

        filt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.filter_btns: dict[str, Gtk.ToggleButton] = {}
        for key, tr_l, en_l in (("all", "Tümü", "All"), ("user", "Kullanıcı", "User"), ("system", "Sistem", "System")):
            btn = Gtk.ToggleButton(label=self._tr(tr_l, en_l))
            btn.set_active(key == "all")
            btn.connect("toggled", self._on_filter_toggled, key)
            filt_row.pack_start(btn, False, False, 0)
            self.filter_btns[key] = btn
        left.pack_start(filt_row, False, False, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(130)
        self.app_listbox = Gtk.ListBox()
        self.app_listbox.get_style_context().add_class("kit-list-card")
        self.app_listbox.connect("row-selected", self._on_app_row_selected)
        scroller.add(self.app_listbox)
        left.pack_start(scroller, True, True, 0)
        split.pack1(left, False, False)

        # Right pane: permissions details
        self.detail_box = detail_panel()
        self.detail_box.get_style_context().remove_class("ds-surface")
        self.detail_box.get_style_context().add_class("ds-surface")
        self.detail_box.set_margin_start(12)
        self.detail_box.set_margin_top(2)
        split.pack2(self.detail_box, True, False)
        self._render_details()
        self._mobile_mode = False
        self._set_mobile_mode(False)

    def _set_mobile_mode(self, narrow: bool) -> None:
        if narrow == self._mobile_mode and self.responsive.get_visible_child_name() == ("mobile" if narrow else "wide"):
            return
        if narrow:
            self.split.remove(self.app_pane)
            self.split.remove(self.detail_box)
            self.mobile_list_page.pack_start(self.app_pane, True, True, 0)
            self.mobile_detail_scroll.add(self.detail_box)
            self.responsive.set_visible_child_name("mobile")
            self.mobile_stack.set_visible_child_name("detail" if self.selected_app is not None else "list")
        else:
            if self.app_pane.get_parent() is self.mobile_list_page:
                self.mobile_list_page.remove(self.app_pane)
            if self.detail_box.get_parent() is self.mobile_detail_scroll:
                self.mobile_detail_scroll.remove(self.detail_box)
            self.split.pack1(self.app_pane, False, False)
            self.split.pack2(self.detail_box, True, False)
            self.responsive.set_visible_child_name("wide")
        self._mobile_mode = narrow

    def sync_responsive_mode(self, width: int) -> None:
        narrow = width < 780
        self._set_mobile_mode(narrow)
        self.app_pane.set_size_request(-1 if narrow else 280, -1)
        self.detail_box.set_margin_start(0 if narrow else 12)
        if not narrow and self.split.get_position() <= 0:
            self.split.set_position(max(280, int(width * 0.60)))

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def _show_banner(self, text: str, level: str = "info") -> None:
        self._clear_box(self.banner_slot)
        if text:
            self.banner_slot.pack_start(inline_banner(text, role=level, language=self._lang()), False, False, 0)
            self.banner_slot.show_all()

    def reload_async(self, force: bool = False) -> None:
        # Page activation can be delivered more than once while a deep link is
        # being resolved. Do not start a second provider scan after the first
        # completed load; explicit Refresh remains a forced operation.
        if self._busy or (self._has_loaded and not force and not self.pending_app_id):
            return
        self._busy = True
        self.refresh_btn.set_sensitive(False)

        def worker() -> None:
            apps = list_flatpak_apps()
            if self.pending_app_id:
                # Let the main-thread retry timer consume deep-link results.
                # This avoids relying on a worker-thread idle source while a
                # second application window is being constructed.
                self._pending_apps = apps
            elif not self._destroyed:
                GLib.idle_add(self._on_apps_loaded, apps)

        threading.Thread(target=worker, daemon=True).start()

    def _on_apps_loaded(self, apps: list[FlatpakAppEntry]) -> bool:
        if self._destroyed:
            return False
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.apps = apps
        self._render_app_list()
        if self.pending_app_id:
            # Deep links may arrive before the ListBox has completed its
            # first allocation.  Select the model entry directly as a
            # deterministic fallback, then mirror the row selection.
            target = next((entry for entry in apps if entry.app_id == self.pending_app_id), None)
            if target is not None:
                # The list renderer may select its first row while it is
                # being populated. A deep link must win over that implicit
                # selection and load the requested application's snapshot
                # directly, even when another row was selected first.
                self.selected_app = target
                self.selected_snapshot = None
                self._render_details()
                self._load_permissions_async(target.app_id)
            self.select_app_by_id(self.pending_app_id)
            # Keep the deep-link id until its permission snapshot arrives.
            # Clearing it here makes a late provider callback indistinguishable
            # from a stale result and leaves the detail view in a loading state.
        return False

    def open_app(self, app_id: str) -> None:
        if not self._has_loaded:
            self.pending_app_id = app_id
            return
        if self.search_text or self.scope_filter != "all":
            self.search_entry.set_text("")
            self.search_text = ""
            self.filter_btns["all"].set_active(True)
            self._render_app_list()
        self.select_app_by_id(app_id)

    def select_app_by_id(self, app_id: str) -> None:
        for row in self.app_listbox.get_children():
            entry = getattr(row, "_app_entry", None)
            if entry and entry.app_id == app_id:
                self.app_listbox.select_row(row)
                return

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().lower()
        self._render_app_list()

    def _on_filter_toggled(self, btn: Gtk.ToggleButton, key: str) -> None:
        if not btn.get_active():
            return
        self.scope_filter = key
        for k, other in self.filter_btns.items():
            if k != key:
                other.set_active(False)
        self._render_app_list()

    def _render_app_list(self) -> None:
        for child in self.app_listbox.get_children():
            self.app_listbox.remove(child)

        filtered = [
            a
            for a in self.apps
            if (self.scope_filter == "all" or a.installation == self.scope_filter)
            and (not self.search_text or self.search_text in a.name.lower() or self.search_text in a.app_id.lower())
        ]
        if not filtered:
            lbl = Gtk.Label(
                label=self._tr("Kurulu Flatpak uygulaması bulunamadı.", "No installed Flatpak apps found."),
                xalign=0,
                wrap=True,
            )
            lbl.set_margin_top(12)
            lbl.set_margin_start(8)
            self.app_listbox.add(lbl)
            self.app_listbox.show_all()
            return

        for app in filtered:
            row = Gtk.ListBoxRow()
            row.get_style_context().add_class("ds-management-row")
            row._app_entry = app  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            box.set_margin_start(8)
            box.set_margin_end(8)
            title = Gtk.Label(label=app.name, xalign=0)
            title.get_style_context().add_class("ds-card-title")
            title.set_ellipsize(Pango.EllipsizeMode.END)
            scope = self.filter_btns.get(app.installation)
            sub = Gtk.Label(label=scope.get_label() if scope else app.installation, xalign=0)
            sub.set_tooltip_text(app.app_id)
            sub.get_style_context().add_class("kit-caption")
            sub.get_style_context().add_class("ds-secondary-text")
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(title, False, False, 0)
            box.pack_start(sub, False, False, 0)
            app_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            app_row.set_margin_start(8)
            icon_theme = Gtk.IconTheme.get_default()
            icon_name = app.app_id if icon_theme is not None and icon_theme.has_icon(app.app_id) else "application-x-executable-symbolic"
            app_row.pack_start(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON), False, False, 0)
            app_row.pack_start(box, True, True, 0)
            row.add(app_row)
            self.app_listbox.add(row)
            if self.selected_app == app:
                self.app_listbox.handler_block_by_func(self._on_app_row_selected)
                self.app_listbox.select_row(row)
                self.app_listbox.handler_unblock_by_func(self._on_app_row_selected)
        self.app_listbox.show_all()
        if self.selected_app is None and self.app_listbox.get_children():
            self.app_listbox.select_row(self.app_listbox.get_children()[0])

    def _on_app_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        entry = getattr(row, "_app_entry", None) if row is not None else None
        if entry is None:
            return
        self.selected_app = entry
        self.selected_snapshot = None
        self._render_details()
        self._load_permissions_async(entry.app_id)
        if self._mobile_mode:
            self.mobile_stack.set_visible_child_name("detail")

    def _load_permissions_async(self, app_id: str) -> None:
        def worker() -> None:
            snap = get_app_permissions(app_id)
            if self.pending_app_id == app_id:
                self._pending_snapshot = snap
            elif not self._destroyed:
                GLib.idle_add(self._on_permissions_loaded, snap)

        threading.Thread(target=worker, daemon=True).start()

    def _on_permissions_loaded(self, snap: FlatpakPermissionsSnapshot) -> bool:
        if self._destroyed:
            return False
        # A deep link can finish its inventory callback while ListBox row
        # selection is still being allocated. Reattach the model entry by ID
        # instead of dropping a valid permission result during that race.
        if snap.app_id == self.pending_app_id:
            self.selected_app = next((entry for entry in self.apps if entry.app_id == snap.app_id), self.selected_app)
        if self.selected_app is None or self.selected_app.app_id != snap.app_id:
            return False
        self.selected_snapshot = snap
        if self.pending_app_id == snap.app_id:
            self.pending_app_id = ""
        self._render_details()
        return False

    def _render_details(self) -> None:
        snap = self.selected_snapshot
        app = self.selected_app
        same_app = app is not None and self._draft_app_id == app.app_id
        category = self._draft_category.get_active_id() if same_app else "filesystem"
        value = self._draft_value.get_text() if same_app else ""
        expanded = same_app and self._manifest.get_expanded()
        self._clear_box(self.detail_box)
        if snap is None or app is None:
            message = (
                self._tr("İzinler yükleniyor…", "Loading permissions…") if app else
                self._tr("İzinlerini incelemek için bir Flatpak uygulaması seçin.", "Select a Flatpak app to inspect its permissions.")
            )
            prompt = Gtk.Label(label=message, xalign=0, wrap=True)
            prompt.get_style_context().add_class("dim-label")
            self.detail_box.pack_start(prompt, False, False, 0)
            prompt.show()
            return

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label=app.name, xalign=0)
        title.set_tooltip_text(snap.app_id)
        title.get_style_context().add_class("ds-section-title")
        title.set_line_wrap(True)
        title.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        head.pack_start(title, True, True, 0)
        head.pack_end(
            status_badge(
                self._tr("Kullanıcı İzinleri Değiştirildi", "Has User Overrides") if snap.has_user_overrides else self._tr("Varsayılan", "Default"),
                "info" if snap.has_user_overrides else "neutral",
            ),
            False,
            False,
            0,
        )
        self.detail_box.pack_start(head, False, False, 0)

        if snap.risky_flags:
            self.detail_box.pack_start(
                inline_banner(
                    self._tr(
                        f"Riskli izinler algılandı: {', '.join(snap.risky_flags)}",
                        f"Risky permissions detected: {', '.join(snap.risky_flags)}",
                    ),
                    role="warning", language=self._lang(),
                ),
                False,
                False,
                0,
            )

        perm_card = settings_group()
        perm_card.pack_start(information_row(self._tr("Uygulama kimliği", "Application ID"), snap.app_id), False, False, 0)
        perm_card.pack_start(information_row(self._tr("Dosya Sistemi", "Filesystems"), ", ".join(snap.filesystems) or self._tr("Yok", "None")), False, False, 0)
        perm_card.pack_start(information_row(self._tr("Soketler", "Sockets"), ", ".join(snap.sockets) or self._tr("Yok", "None")), False, False, 0)
        perm_card.pack_start(information_row(self._tr("Cihazlar", "Devices"), ", ".join(snap.devices) or self._tr("Yok", "None")), False, False, 0)
        env_str = ", ".join(f"{k}={v}" for k, v in snap.env_vars.items()) or self._tr("Yok", "None")
        perm_card.pack_start(information_row(self._tr("Ortam Değişkenleri", "Environment"), env_str), False, False, 0)
        # Permission manifests can be verbose; keep the editable override panel
        # immediately visible and expose raw source details on demand.
        perm_expander = self._manifest = Gtk.Expander(label=self._tr("Manifest İzinleri", "Manifest Permissions"))
        perm_expander.set_expanded(expanded)
        perm_expander.add(perm_card)
        self.detail_box.pack_start(perm_expander, False, False, 0)

        # User override editor
        edit_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        edit_card.get_style_context().add_class("ds-surface")
        elbl = Gtk.Label(label=self._tr("Kullanıcı İzinlerini Düzenle", "Edit User Permissions"), xalign=0, wrap=True)
        elbl.get_style_context().add_class("ds-card-title")
        edit_card.pack_start(elbl, False, False, 0)

        self._draft_app_id = app.app_id
        # Present manifest-supported permissions as understandable controls.
        # Each toggle maps directly to the existing, confirmation-gated
        # backend operation; no new permission capability is introduced.
        categories = Gtk.Notebook()
        categories.set_show_border(False)
        category_values = {
            "filesystem": tuple(snap.filesystems),
            "socket": tuple(snap.sockets),
            "device": tuple(snap.devices),
            "share": (),
        }
        category_labels = (
            ("filesystem", self._tr("Dosya erişimi", "File access")),
            ("socket", self._tr("Ağ ve soket", "Network and sockets")),
            ("device", self._tr("Cihazlar", "Devices")),
            ("share", self._tr("Paylaşımlar", "Shares")),
        )

        def human_value(raw: str) -> str:
            return raw.replace("xdg-", "XDG ").replace(";", ", ").replace("/", " / ")

        for cat_id, cat_label in category_labels:
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            panel.set_margin_top(6)
            values = category_values[cat_id]
            if values:
                for raw in values:
                    check = Gtk.CheckButton(label=human_value(raw))
                    check.set_active(True)
                    check.set_tooltip_text(raw)
                    check.get_accessible().set_name(f"{cat_label}: {raw}")
                    check.connect("toggled", lambda btn, c=cat_id, v=raw: self._apply_override(snap.app_id, c, v, btn.get_active()))
                    panel.pack_start(check, False, False, 0)
            else:
                panel.pack_start(Gtk.Label(label=self._tr("Bu uygulama için tanımlı izin yok.", "No declared permissions for this category."), xalign=0), False, False, 0)
            categories.append_page(panel, Gtk.Label(label=cat_label))
        edit_card.pack_start(categories, False, False, 0)

        # Values outside the known manifest categories remain available to
        # advanced users through the same validated backend path.
        advanced = Gtk.Expander(label=self._tr("Gelişmiş izin değeri", "Advanced permission value"))
        advanced_form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        fields = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cat_combo = self._draft_category = Gtk.ComboBoxText()
        for c_id, c_lbl in category_labels:
            cat_combo.append(c_id, c_lbl)
        cat_combo.set_active_id(category)
        val_entry = self._draft_value = Gtk.Entry(text=value, width_chars=16)
        val_entry.set_placeholder_text(self._tr("Örn. host veya wayland", "e.g. host or wayland"))
        fields.pack_start(cat_combo, False, False, 0)
        fields.pack_start(val_entry, True, True, 0)
        advanced_form.pack_start(fields, False, False, 0)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        allow_btn = Gtk.Button(label=self._tr("İzin ver", "Allow"))
        allow_btn.get_style_context().add_class("suggested-action")
        deny_btn = Gtk.Button(label=self._tr("Kaldır", "Deny"))
        allow_btn.connect("clicked", lambda _b: self._apply_override(snap.app_id, cat_combo.get_active_id() or "filesystem", val_entry.get_text(), True))
        deny_btn.connect("clicked", lambda _b: self._apply_override(snap.app_id, cat_combo.get_active_id() or "filesystem", val_entry.get_text(), False))
        actions.pack_start(allow_btn, False, False, 0)
        actions.pack_start(deny_btn, False, False, 0)
        advanced_form.pack_start(actions, False, False, 0)
        advanced.add(advanced_form)
        edit_card.pack_start(advanced, False, False, 0)

        reset_btn = Gtk.Button(label=self._tr("Varsayılan İzinleri Geri Yükle", "Reset User Overrides"))
        reset_btn.set_halign(Gtk.Align.START)
        reset_btn.set_sensitive(snap.has_user_overrides)
        reset_btn.connect("clicked", lambda _b: self._reset_overrides(snap.app_id))
        edit_card.pack_start(reset_btn, False, False, 0)
        self.detail_box.pack_start(edit_card, False, False, 0)

        self.detail_box.show_all()

    def _apply_override(self, app_id: str, category: str, value: str, allow: bool) -> None:
        try:
            preview = preview_override_change(app_id, category=category, value=value, allow=allow)
        except ValueError as exc:
            self._show_banner(str(exc), "error")
            return

        if preview.risky:
            dlg = Gtk.MessageDialog(
                transient_for=self.window,
                flags=0,
                message_type=Gtk.MessageType.WARNING,
                buttons=Gtk.ButtonsType.OK_CANCEL,
                text=self._tr("Riskli İzin Onayı", "Confirm Risky Permission"),
            )
            dlg.format_secondary_text(f"{preview.risk_reason}\n\n{' '.join(preview.argv)}")
            resp = dlg.run()
            dlg.destroy()
            if resp != Gtk.ResponseType.OK:
                return

        ok, msg = apply_user_override(preview)
        self.history_store.record(
            category="permissions",
            action="override",
            target=app_id,
            status="success" if ok else "failed",
            detail=" ".join(preview.argv),
        )
        self._show_banner(msg, "info" if ok else "error")
        if ok:
            self._load_permissions_async(app_id)

    def _reset_overrides(self, app_id: str) -> None:
        ok, msg = reset_user_overrides(app_id)
        self.history_store.record(
            category="permissions",
            action="reset",
            target=app_id,
            status="success" if ok else "failed",
            detail=msg,
        )
        self._show_banner(msg, "info" if ok else "error")
        if ok:
            self._load_permissions_async(app_id)

    def refresh_texts(self) -> None:
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Flatpak uygulaması ara…", "Search Flatpak apps…"))
        for key, labels in {
            "all": ("Tümü", "All"), "user": ("Kullanıcı", "User"), "system": ("Sistem", "System"),
        }.items():
            self.filter_btns[key].set_label(self._tr(*labels))
        self.header.set_texts(
            self._tr("Flatpak Uygulama İzinleri", "Flatpak Application Permissions"),
            self._tr(
                "Kurulu Flatpak uygulamalarının izinlerini inceleyin ve kullanıcı izinlerini düzenleyin.",
                "Safely inspect manifest permissions and manage user-scope Flatpak overrides.",
            ),
        )
        if self._has_loaded:
            self._render_app_list()
        self._render_details()
