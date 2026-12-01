"""Flatpak Application Permissions page controller (Section 8)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # type: ignore

from zorin_ui.gtk3 import empty_state, info_row, inline_banner, page_header

from studio.core.history import ActionHistoryStore
from studio.permissions.flatpak import (
    apply_user_override,
    get_app_permissions,
    list_flatpak_apps,
    preview_override_change,
    reset_user_overrides,
)
from studio.permissions.models import FlatpakAppEntry, FlatpakPermissionsSnapshot
from studio.ui.components import status_badge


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

        self.header = page_header(
            self._tr("Flatpak Uygulama İzinleri", "Flatpak Application Permissions"),
            self._tr(
                "Kurulu Flatpak uygulamalarının manifest ve kullanıcı override izinlerini güvenle yönetin.",
                "Safely inspect manifest permissions and manage user-scope Flatpak overrides.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_slot, False, False, 0)

        split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        split.set_vexpand(True)
        self.container.pack_start(split, True, True, 0)

        # Left pane: apps list
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_size_request(260, -1)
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
        self.app_listbox = Gtk.ListBox()
        self.app_listbox.connect("row-selected", self._on_app_row_selected)
        scroller.add(self.app_listbox)
        left.pack_start(scroller, True, True, 0)
        split.pack1(left, False, False)

        # Right pane: permissions details
        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.detail_box.set_margin_start(12)
        self.detail_box.pack_start(
            empty_state(
                self._tr("Uygulama Seçin", "Select an Application"),
                self._tr(
                    "İzinlerini ve kullanıcı geçersiz kılmalarını incelemek için soldan bir Flatpak uygulaması seçin.",
                    "Select a Flatpak application on the left to inspect its permissions and user overrides.",
                ),
                icon_name="security-high-symbolic",
            ),
            True,
            True,
            0,
        )
        split.pack2(self.detail_box, True, False)

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def _show_banner(self, text: str, level: str = "info") -> None:
        self._clear_box(self.banner_slot)
        if text:
            self.banner_slot.pack_start(inline_banner(text, role=level), False, False, 0)
            self.banner_slot.show_all()

    def reload_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.set_sensitive(False)

        def worker() -> None:
            apps = list_flatpak_apps()
            if not self._destroyed:
                GLib.idle_add(self._on_apps_loaded, apps)

        threading.Thread(target=worker, daemon=True).start()

    def _on_apps_loaded(self, apps: list[FlatpakAppEntry]) -> bool:
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.apps = apps
        self._render_app_list()
        if self.pending_app_id:
            self.select_app_by_id(self.pending_app_id)
            self.pending_app_id = ""
        return False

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
            )
            lbl.set_margin_top(12)
            lbl.set_margin_start(8)
            self.app_listbox.add(lbl)
            self.app_listbox.show_all()
            return

        for app in filtered:
            row = Gtk.ListBoxRow()
            row._app_entry = app  # type: ignore[attr-defined]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.set_margin_top(6)
            box.set_margin_bottom(6)
            box.set_margin_start(8)
            box.set_margin_end(8)
            title = Gtk.Label(label=app.name, xalign=0)
            title.set_ellipsize(Pango.EllipsizeMode.END)
            sub = Gtk.Label(label=f"{app.app_id} ({app.installation})", xalign=0)
            sub.get_style_context().add_class("kit-caption")
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(title, False, False, 0)
            box.pack_start(sub, False, False, 0)
            row.add(box)
            self.app_listbox.add(row)
        self.app_listbox.show_all()

    def _on_app_row_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        entry = getattr(row, "_app_entry", None) if row is not None else None
        if entry is None:
            return
        self.selected_app = entry
        self._load_permissions_async(entry.app_id)

    def _load_permissions_async(self, app_id: str) -> None:
        def worker() -> None:
            snap = get_app_permissions(app_id)
            if not self._destroyed:
                GLib.idle_add(self._on_permissions_loaded, snap)

        threading.Thread(target=worker, daemon=True).start()

    def _on_permissions_loaded(self, snap: FlatpakPermissionsSnapshot) -> bool:
        self.selected_snapshot = snap
        self._render_details()
        return False

    def _render_details(self) -> None:
        self._clear_box(self.detail_box)
        snap = self.selected_snapshot
        app = self.selected_app
        if snap is None or app is None:
            return

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label=f"{app.name} ({snap.app_id})", xalign=0)
        title.get_style_context().add_class("kit-card-title")
        head.pack_start(title, True, True, 0)
        head.pack_end(
            status_badge(
                self._tr("Kullanıcı Override Var", "Has User Overrides") if snap.has_user_overrides else self._tr("Varsayılan", "Default"),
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
                    role="warning",
                ),
                False,
                False,
                0,
            )

        perm_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        perm_card.get_style_context().add_class("kit-card")
        perm_card.pack_start(info_row(self._tr("Dosya Sistemi", "Filesystems"), ", ".join(snap.filesystems) or self._tr("Yok", "None")), False, False, 0)
        perm_card.pack_start(info_row(self._tr("Soketler", "Sockets"), ", ".join(snap.sockets) or self._tr("Yok", "None")), False, False, 0)
        perm_card.pack_start(info_row(self._tr("Cihazlar", "Devices"), ", ".join(snap.devices) or self._tr("Yok", "None")), False, False, 0)
        env_str = ", ".join(f"{k}={v}" for k, v in snap.env_vars.items()) or self._tr("Yok", "None")
        perm_card.pack_start(info_row(self._tr("Ortam Değişkenleri", "Environment"), env_str), False, False, 0)
        self.detail_box.pack_start(perm_card, False, False, 0)

        # User override editor
        edit_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        edit_card.get_style_context().add_class("kit-card")
        elbl = Gtk.Label(label=self._tr("Kullanıcı Override Düzenle (--user)", "Edit User Override (--user)"), xalign=0)
        elbl.get_style_context().add_class("kit-card-title")
        edit_card.pack_start(elbl, False, False, 0)

        form = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cat_combo = Gtk.ComboBoxText()
        for c_id, c_lbl in (
            ("filesystem", self._tr("Dosya Sistemi", "Filesystem")),
            ("socket", self._tr("Soket", "Socket")),
            ("device", self._tr("Cihaz", "Device")),
            ("share", self._tr("Paylaşım", "Share")),
        ):
            cat_combo.append(c_id, c_lbl)
        cat_combo.set_active_id("filesystem")
        form.pack_start(cat_combo, False, False, 0)

        val_entry = Gtk.Entry()
        val_entry.set_placeholder_text("xdg-documents, host, wayland, network...")
        form.pack_start(val_entry, True, True, 0)

        allow_btn = Gtk.Button(label=self._tr("İzin Ver", "Allow"))
        allow_btn.get_style_context().add_class("suggested-action")
        deny_btn = Gtk.Button(label=self._tr("Kaldır", "Deny"))
        allow_btn.connect("clicked", lambda _b: self._apply_override(snap.app_id, cat_combo.get_active_id() or "filesystem", val_entry.get_text(), True))
        deny_btn.connect("clicked", lambda _b: self._apply_override(snap.app_id, cat_combo.get_active_id() or "filesystem", val_entry.get_text(), False))
        form.pack_start(allow_btn, False, False, 0)
        form.pack_start(deny_btn, False, False, 0)
        edit_card.pack_start(form, False, False, 0)

        reset_btn = Gtk.Button(label=self._tr("Varsayılan İzinlere Dön (--reset)", "Reset User Overrides"))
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
        self.header.set_texts(
            self._tr("Flatpak Uygulama İzinleri", "Flatpak Application Permissions"),
            self._tr(
                "Kurulu Flatpak uygulamalarının manifest ve kullanıcı override izinlerini güvenle yönetin.",
                "Safely inspect manifest permissions and manage user-scope Flatpak overrides.",
            ),
        )
        if self._has_loaded:
            self._render_app_list()
            self._render_details()
