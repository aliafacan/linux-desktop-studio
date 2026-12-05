"""GNOME Extensions Manager page controller (Faz 4 / Section 4)."""

from __future__ import annotations

from dataclasses import replace
import subprocess
import threading
import os
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner

from studio.core.capabilities import detect_capabilities
from studio.core.history import ActionHistoryStore
from studio.extensions.manager import (
    detect_extension_conflicts,
    disable_extension,
    enable_extension,
    install_extension_by_uuid,
    list_installed_extensions,
    open_extension_prefs,
    search_extensions,
    uninstall_user_extension,
)
from studio.extensions.models import ExtensionCatalogItem, ExtensionInfo
from studio.ui.components import compact_toolbar, status_badge
from studio.ui.presentation import (
    ContextActionMenu,
    EmptyState,
    OverflowMenuButton,
    StudioPageHeader,
    ManagementColumn,
    ManagementList,
    bind_row_context_menu,
    copy_to_clipboard,
)


class ExtensionsPageController:
    """GTK3 controller for GNOME Shell Extensions management and discovery."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.extensions: list[ExtensionInfo] = []
        self.catalog_items: list[ExtensionCatalogItem] = []
        self._catalog_searched = False
        self._catalog_error = ""
        self._supported = False
        self.scope_filter = "all"
        self.search_query = ""
        self._has_loaded = False
        self._busy = False
        self._destroyed = False
        self._selected_extension: ExtensionInfo | None = None
        self._detail_open = False
        self._programmatic_selection = False
        self._sort_key: str | None = None
        self._sort_descending = False
        self._extension_rows = {}
        self._extension_by_row = {}
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def cleanup(self) -> None:
        self._destroyed = True

    def _build_ui(self) -> None:
        self.container.set_spacing(8)
        self.refresh_btn = Gtk.Button()
        self.refresh_btn.add(Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON))
        self.refresh_btn.set_tooltip_text(self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_accessible().set_name(self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions = (self.refresh_btn,)

        self.header = StudioPageHeader(
            self._tr("GNOME Eklentileri", "GNOME Extensions"),
            self._tr(
                "Kurulu kullanıcı ve sistem eklentilerini yönetin, uyumluluk ve çakışmaları inceleyin.",
                "Manage installed user and system extensions, compatibility, and conflicts.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.banner_slot.set_no_show_all(True)
        self.banner_slot.hide()
        self.container.pack_start(self.banner_slot, False, False, 0)

        self.notebook = Gtk.Notebook(scrollable=True)
        self.notebook.get_style_context().add_class("ds-extensions-notebook")
        self.notebook.set_vexpand(True)
        self.container.pack_start(self.notebook, True, True, 0)

        # Tab 1: Installed
        installed_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        installed_tab.set_margin_top(4)
        self.installed_tab = installed_tab

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.installed_toolbar = toolbar
        toolbar.get_style_context().add_class("ds-surface")
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Eklenti adı veya UUID ara...", "Search extension name or UUID..."))
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, True, True, 0)
        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.filter_btns: dict[str, Gtk.ToggleButton] = {}
        for key, tr_lbl, en_lbl in (
            ("all", "Tümü", "All"),
            ("user", "Kullanıcı", "User"),
            ("system", "Sistem", "System"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_lbl, en_lbl))
            btn.set_active(key == "all")
            btn.connect("toggled", self._on_filter_toggled, key)
            btn.get_style_context().add_class("filter-chip")
            filters.pack_start(btn, False, False, 0)
            self.filter_btns[key] = btn
        toolbar.pack_start(filters, False, False, 0)
        installed_tab.pack_start(toolbar, False, False, 0)

        self.installed_workspace = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.installed_workspace.set_wide_handle(True)
        self._paned_configured = False
        self._narrow_mode = False
        self.installed_list = Gtk.ListBox()
        self.installed_list.get_style_context().add_class("kit-list-card")
        self.installed_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.installed_list.connect("row-selected", self._on_extension_selected)
        self.installed_list.connect("row-activated", self._on_extension_activated)
        self._context_menu = ContextActionMenu(self.installed_list)
        bind_row_context_menu(
            self.installed_list,
            self._context_menu,
            lambda r: self._extension_context_items(self._extension_by_row[r])
            if r in self._extension_by_row
            else [],
        )
        self.installed_scroll = Gtk.ScrolledWindow()
        self.installed_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.installed_scroll.set_propagate_natural_height(False)
        self.installed_scroll.set_propagate_natural_width(False)
        self.installed_scroll.set_min_content_width(1)
        self.installed_scroll.set_min_content_height(1)
        self.management_list = ManagementList(
            (
                ManagementColumn(self._tr("Eklenti", "Extension"), 0, True),
                ManagementColumn(self._tr("Kapsam", "Scope"), 92, False),
                ManagementColumn(self._tr("Sürüm", "Version"), 70, False),
                ManagementColumn(self._tr("Uyumluluk", "Compatibility"), 116, False),
                ManagementColumn(self._tr("Etkin", "Enabled"), 70, False),
                ManagementColumn(self._tr("İşlemler", "Actions"), 48, False),
            ),
            self.installed_list,
        )
        self.installed_scroll.add(self.management_list)
        self.management_list.set_sort_handler(self._on_sort)
        self.installed_workspace.pack1(self.installed_scroll, resize=True, shrink=True)
        self.extension_detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.extension_detail.set_margin_start(20)
        self.extension_detail.set_margin_top(12)
        self.extension_detail.set_margin_end(8)
        self.back_to_extensions = Gtk.Button(label=self._tr("‹ Geri", "‹ Back"), halign=Gtk.Align.START)
        self.back_to_extensions.connect("clicked", lambda _button: self._show_extension_list())
        self.extension_detail.pack_start(self.back_to_extensions, False, False, 0)
        self.extension_detail_scroll = Gtk.ScrolledWindow()
        self.extension_detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.extension_detail_scroll.set_propagate_natural_height(False)
        self.extension_detail_scroll.set_propagate_natural_width(False)
        self.extension_detail_scroll.set_min_content_width(1)
        self.extension_detail_scroll.set_min_content_height(1)
        self.extension_detail_scroll.add(self.extension_detail)
        self.extension_workspace = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        self.extension_workspace.pack_start(self.extension_detail_scroll, True, True, 0)
        self.installed_workspace.pack2(self.extension_workspace, resize=True, shrink=True)
        installed_tab.pack_start(self.installed_workspace, True, True, 0)
        installed_tab.connect("size-allocate", self._on_installed_resize)
        self.installed_tab_lbl = Gtk.Label(label=self._tr("Kurulu", "Installed"))
        self.notebook.append_page(installed_tab, self.installed_tab_lbl)

        # Tab 2: Discover
        discover_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        discover_tab.set_margin_top(10)
        disc_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        disc_bar.get_style_context().add_class("ds-surface")
        self.discover_entry = Gtk.SearchEntry()
        self.discover_entry.set_placeholder_text(self._tr("extensions.gnome.org üzerinde ara...", "Search extensions.gnome.org..."))
        self.discover_entry.connect("activate", lambda _e: self._run_discover_search())
        disc_bar.pack_start(self.discover_entry, True, True, 0)
        self.discover_btn = Gtk.Button(label=self._tr("Ara", "Search"))
        self.discover_btn.get_style_context().add_class("suggested-action")
        self.discover_btn.connect("clicked", lambda _b: self._run_discover_search())
        disc_bar.pack_start(self.discover_btn, False, False, 0)
        discover_tab.pack_start(disc_bar, False, False, 0)

        self.discover_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.discover_scroll = Gtk.ScrolledWindow()
        self.discover_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.discover_scroll.set_propagate_natural_height(False)
        self.discover_scroll.set_min_content_height(1)
        self.discover_scroll.add(self.discover_list)
        discover_tab.pack_start(self.discover_scroll, True, True, 0)
        self.discover_tab_lbl = Gtk.Label(label=self._tr("Keşfet", "Discover"))
        self.notebook.append_page(discover_tab, self.discover_tab_lbl)

        # Tab 3: Updates & Compatibility
        updates_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        updates_tab.set_margin_top(10)
        self.updates_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.updates_list.set_margin_top(6)
        self.updates_scroll = Gtk.ScrolledWindow()
        self.updates_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.updates_scroll.set_propagate_natural_height(False)
        self.updates_scroll.set_min_content_height(1)
        self.updates_scroll.add(self.updates_list)
        updates_tab.pack_start(self.updates_scroll, True, True, 0)
        self.updates_tab_lbl = Gtk.Label(label=self._tr("Uyumluluk", "Compatibility"))
        self.notebook.append_page(updates_tab, self.updates_tab_lbl)
        self._render_catalog()

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def _show_banner(self, text: str, level: str = "info") -> None:
        self._clear_box(self.banner_slot)
        if text:
            banner = inline_banner(text, role=level, language=self._lang())
            self.banner_slot.pack_start(banner, False, False, 0)
            banner.show_all()
            self.banner_slot.show()
        else:
            self.banner_slot.hide()

    def reload_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.set_sensitive(False)
        self._render_installed(self._supported)

        def worker() -> None:
            caps = detect_capabilities()
            exts = list_installed_extensions(shell_version=caps.gnome_shell_version)
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, exts, caps.gnome_shell_version is not None or caps.gnome_extensions_cli)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, exts: list[ExtensionInfo], supported: bool) -> bool:
        if self._destroyed:
            return False
        self._supported = supported
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.extensions = exts
        self._render_installed(supported)
        self._render_updates()
        return False

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_query = entry.get_text().strip().lower()
        self._render_installed(self._supported)

    def _on_sort(self, index: int, descending: bool) -> None:
        self._sort_key = ("name", "scope", "version", "compatible", "enabled", "name")[index]
        self._sort_descending = descending
        self._render_installed(self._supported)

    def _on_filter_toggled(self, btn: Gtk.ToggleButton, key: str) -> None:
        if not btn.get_active():
            if self.scope_filter == key:
                btn.set_active(True)
            return
        self.scope_filter = key
        for k, other in self.filter_btns.items():
            if k != key:
                other.set_active(False)
        self._render_installed(self._supported)

    def _render_installed(self, supported: bool) -> None:
        scroll_value = self.installed_scroll.get_vadjustment().get_value()
        for row in self.installed_list.get_children():
            self.installed_list.remove(row)
        self._extension_rows.clear()
        self._extension_by_row.clear()

        def add_empty(title: str, detail: str, icon: str = "application-x-addon-symbolic") -> None:
            row = Gtk.ListBoxRow()
            row.add(EmptyState(title, detail, icon))
            self.installed_list.add(row)

        if self._busy and not self._has_loaded:
            add_empty(self._tr("Eklentiler yükleniyor…", "Loading extensions…"),
                      self._tr("GNOME Shell eklentileri taranıyor.", "Scanning installed GNOME Shell extensions."),
                      "emblem-synchronizing-symbolic")
            self.installed_list.show_all()
            return
        if not supported and not self.extensions:
            add_empty(self._tr("GNOME Eklentileri Kullanılamıyor", "GNOME Extensions Unavailable"),
                      self._tr("Bu oturumda GNOME Shell veya gnome-extensions aracı algılanmadı.",
                               "GNOME Shell or gnome-extensions CLI was not detected in this session."),
                      "dialog-information-symbolic")
            self.installed_list.show_all()
            return

        conflicts = detect_extension_conflicts(self.extensions)
        for cw in conflicts:
            row = Gtk.ListBoxRow()
            row.add(inline_banner(f"{cw.message} ({', '.join(cw.uuids)})", role="warning"))
            self.installed_list.add(row)

        filtered = [
            e
            for e in self.extensions
            if (self.scope_filter == "all" or e.scope == self.scope_filter)
            and (not self.search_query or self.search_query in e.name.lower() or self.search_query in e.uuid.lower())
        ]
        if self._sort_key is not None:
            filtered.sort(key=lambda ext: str(getattr(ext, self._sort_key, "")).casefold(), reverse=self._sort_descending)
        if not filtered:
            add_empty(self._tr("Eşleşen eklenti yok", "No matching extensions") if self.extensions else
                      self._tr("Kurulu eklenti yok", "No installed extensions"),
                      self._tr("Arama veya kapsam filtresini temizleyin.", "Clear the search or scope filter.") if self.extensions else "")
            self.installed_list.show_all()
            return

        for ext in filtered:
            row = self._build_extension_row(ext)
            self._extension_rows[ext.uuid] = row
            self._extension_by_row[row] = ext
            self.installed_list.add(row)
        selected = next((row for ext in filtered if self._selected_extension and ext.uuid == self._selected_extension.uuid
                         for row in (self._extension_rows[ext.uuid],)), None)
        self._programmatic_selection = True
        self.installed_list.select_row(selected or self._extension_rows[filtered[0].uuid])
        self._programmatic_selection = False
        self.installed_list.show_all()
        self._render_extension_detail(self._selected_extension or filtered[0])
        GLib.idle_add(lambda: (self.installed_scroll.get_vadjustment().set_value(scroll_value), False)[1])

    def _on_installed_resize(self, _widget, allocation) -> None:
        if allocation is None or allocation.width <= 0:
            return
        narrow = allocation.width < 700
        if not narrow and self._detail_open and not self._paned_configured:
            # Keep enough room for the identity column (short names such as
            # “Add to Desktop” must remain readable) while retaining a
            # compact inspector pane.
            pos = max(430, min(int(allocation.width * 0.65), allocation.width - 360))
            self.installed_workspace.set_position(pos)
            self._paned_configured = True
        if narrow != self._narrow_mode:
            self._narrow_mode = narrow
            GLib.idle_add(self._sync_detail_layout)

    def _sync_detail_layout(self) -> bool:
        show_detail = self._detail_open and self._selected_extension is not None
        if show_detail and not self._narrow_mode:
            width = self.installed_workspace.get_allocated_width()
            if width > 0 and not self._paned_configured:
                self.installed_workspace.set_position(max(430, min(int(width * 0.65), width - 360)))
                self._paned_configured = True
            self.installed_scroll.show()
            self.extension_workspace.show_all()
        elif show_detail:
            self.installed_scroll.hide()
            self.extension_workspace.show_all()
        else:
            self.extension_workspace.hide()
            self.installed_scroll.show()
        self.installed_toolbar.set_visible(not (self._narrow_mode and self._detail_open))
        self.back_to_extensions.set_visible(show_detail)
        return GLib.SOURCE_REMOVE

    def _show_extension_list(self) -> None:
        self._detail_open = False
        self._sync_detail_layout()

    def _on_extension_selected(self, _list, row) -> None:
        ext = self._extension_by_row.get(row) if row else None
        if ext is None:
            return
        self._selected_extension = ext
        self._render_extension_detail(ext)
        if not self._programmatic_selection:
            self._detail_open = self._narrow_mode
        self._sync_detail_layout()

    def _on_extension_activated(self, _list, row) -> None:
        """Open the inspector only on an explicit row activation/double-click."""
        ext = self._extension_by_row.get(row) if row else None
        if ext is None:
            return
        self._selected_extension = ext
        self._detail_open = True
        self._render_extension_detail(ext)
        self._sync_detail_layout()

    def _render_extension_detail(self, ext: ExtensionInfo) -> None:
        for child in self.extension_detail.get_children():
            if child is not self.back_to_extensions:
                self.extension_detail.remove(child)
        self.extension_detail.reorder_child(self.back_to_extensions, 0)
        title = Gtk.Label(label=ext.name, xalign=0, wrap=True)
        title.get_style_context().add_class("ds-device-name")
        self.extension_detail.pack_start(title, False, False, 0)
        description = Gtk.Label(label=ext.description or self._tr("Açıklama yok.", "No description provided."), xalign=0, wrap=True)
        description.get_style_context().add_class("ds-secondary-text")
        self.extension_detail.pack_start(description, False, False, 0)
        metadata = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for label, value in ((self._tr("Durum", "Status"), self._tr("Etkin", "Enabled") if ext.enabled else self._tr("Devre dışı", "Disabled")),
                             (self._tr("Kapsam", "Scope"), self._tr("Kullanıcı", "User") if ext.scope == "user" else self._tr("Sistem", "System")),
                             (self._tr("Uyumluluk", "Compatibility"), self._tr("Uyumlu", "Compatible") if ext.compatible else self._tr("Uyumsuz", "Incompatible")),
                             (self._tr("Sürüm", "Version"), str(ext.version or "—"))):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            key = Gtk.Label(label=label, xalign=0)
            key.get_style_context().add_class("ds-secondary-text")
            key.set_size_request(104, -1)
            val = Gtk.Label(label=value, xalign=0, wrap=True, selectable=True)
            line.pack_start(key, False, False, 0)
            line.pack_start(val, True, True, 0)
            metadata.pack_start(line, False, False, 0)
        self.extension_detail.pack_start(metadata, False, False, 0)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if ext.has_prefs:
            button = Gtk.Button(label=self._tr("Ayarlar", "Settings"))
            button.connect("clicked", lambda _b, u=ext.uuid: self._on_open_prefs(u))
            actions.pack_start(button, False, False, 0)
        if ext.path and os.path.isdir(ext.path):
            folder = Gtk.Button(label=self._tr("Klasörü aç", "Open folder"))
            folder.connect("clicked", lambda _b, p=ext.path: subprocess.Popen(["xdg-open", p]))
            actions.pack_start(folder, False, False, 0)
        if ext.scope == "user":
            detail_more = OverflowMenuButton(
                [(self._tr("Kaldır", "Remove"), lambda e=ext: self._on_uninstall_clicked(e), True, True)],
                tooltip=self._tr("Diğer eylemler", "More actions"),
                accessible_name=self._tr(f"{ext.name} eylemleri", f"Actions for {ext.name}"),
            )
            actions.pack_start(detail_more, False, False, 0)
        self.extension_detail.pack_start(actions, False, False, 0)
        technical = Gtk.Expander(label=self._tr("Teknik ayrıntılar", "Technical details"))
        technical.set_expanded(False)
        technical_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6)
        for label, value in (("UUID", ext.uuid), (self._tr("Konum", "Location"), ext.path)):
            if not value:
                continue
            key = Gtk.Label(label=label, xalign=0)
            key.get_style_context().add_class("ds-secondary-text")
            val = Gtk.Label(label=value, xalign=0, wrap=True, selectable=True)
            technical_box.pack_start(key, False, False, 0)
            technical_box.pack_start(val, False, False, 0)
        technical.add(technical_box)
        self.extension_detail.pack_start(technical, False, False, 0)
        self.extension_detail.show_all()
        self.back_to_extensions.set_visible(self._narrow_mode and self._detail_open)

    def _extension_context_items(self, ext: ExtensionInfo) -> list[tuple]:
        items: list[tuple] = []
        if ext.has_prefs:
            items.append((
                self._tr("Ayarları aç", "Open settings"),
                lambda u=ext.uuid: self._on_open_prefs(u),
                True,
                False,
                "preferences-system-symbolic",
            ))
        toggle_lbl = self._tr("Devre dışı bırak", "Disable") if ext.enabled else self._tr("Etkinleştir", "Enable")
        items.append((
            toggle_lbl,
            lambda e=ext: self._toggle_extension_from_menu(e),
            True,
            False,
            "media-playback-pause-symbolic" if ext.enabled else "media-playback-start-symbolic",
        ))
        items.append((
            self._tr("Ayrıntıları görüntüle", "View details"),
            lambda u=ext.uuid: self._select_extension_by_uuid(u),
            True,
            False,
            "dialog-information-symbolic",
        ))
        if ext.path and os.path.isdir(ext.path):
            items.append((
                self._tr("Klasörü aç", "Open folder"),
                lambda p=ext.path: subprocess.Popen(["xdg-open", p]),
                True,
                False,
                "folder-open-symbolic",
            ))
        items.append((
            self._tr("UUID kopyala", "Copy UUID"),
            lambda u=ext.uuid: copy_to_clipboard(self.installed_list, u),
            True,
            False,
            "edit-copy-symbolic",
        ))
        if ext.scope == "user":
            items.append(("---", lambda: None, True, False))
            items.append((
                self._tr("Kaldır", "Remove"),
                lambda e=ext: self._on_uninstall_clicked(e),
                True,
                True,
                "user-trash-symbolic",
            ))
        return items

    def _toggle_extension_from_menu(self, ext: ExtensionInfo) -> None:
        row = self._extension_rows.get(ext.uuid)
        if row is not None:
            for child in row.get_children():
                if isinstance(child, Gtk.Box):
                    for sub in child.get_children():
                        if isinstance(sub, Gtk.Switch):
                            sub.set_active(not ext.enabled)
                            return

    def _build_extension_row(self, ext: ExtensionInfo) -> Gtk.Widget:
        row = Gtk.ListBoxRow()
        row.get_style_context().add_class("ds-management-row")
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name("application-x-addon-symbolic", Gtk.IconSize.DIALOG)
        icon.set_pixel_size(24)
        icon.get_style_context().add_class("ds-icon")
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_hexpand(True)
        name_lbl = Gtk.Label(label=ext.name, xalign=0)
        name_lbl.get_style_context().add_class("ds-card-title")
        name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        name_lbl.set_tooltip_text(f"{ext.name}\n{ext.uuid}")
        short_description = " ".join((ext.description or self._tr("Açıklama yok", "No description")).split())
        desc_lbl = Gtk.Label(label=short_description, xalign=0)
        desc_lbl.get_style_context().add_class("ds-secondary-text")
        desc_lbl.set_lines(1)
        desc_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        desc_lbl.set_tooltip_text(short_description)
        info_box.pack_start(name_lbl, False, False, 0)
        info_box.pack_start(desc_lbl, False, False, 0)
        card.pack_start(info_box, True, True, 0)

        scope_text = self._tr("Kullanıcı", "User") if ext.scope == "user" else self._tr("Sistem", "System")
        scope_badge = status_badge(scope_text, "neutral")
        scope_badge.set_valign(Gtk.Align.CENTER)
        card.pack_start(ManagementList.cell(scope_badge, 92), False, False, 0)

        ver_lbl = Gtk.Label(label=f"v{ext.version}" if ext.version else "—", xalign=0.5)
        ver_lbl.get_style_context().add_class("ds-technical-text")
        card.pack_start(ManagementList.cell(ver_lbl, 70), False, False, 0)

        compat_text = self._tr("Uyumlu", "Compatible") if ext.compatible else self._tr("Uyumsuz", "Incompatible")
        compat_badge = status_badge(compat_text, "success" if ext.compatible else "warning")
        compat_badge.set_valign(Gtk.Align.CENTER)
        card.pack_start(ManagementList.cell(compat_badge, 116), False, False, 0)

        sw = Gtk.Switch(valign=Gtk.Align.CENTER)
        sw.get_accessible().set_name(self._tr(f'{ext.name} eklentisi', f'{ext.name} extension'))
        sw.set_tooltip_text(self._tr("Eklentiyi etkinleştir veya devre dışı bırak", "Enable or disable extension"))
        sw.set_active(ext.enabled)
        sw._ds_state_handler = sw.connect("state-set", self._on_switch_toggled, ext.uuid)
        card.pack_start(ManagementList.cell(sw, 70), False, False, 0)
        menu = OverflowMenuButton(
            self._extension_context_items(ext),
            tooltip=self._tr("Diğer eylemler", "More actions"),
            accessible_name=self._tr(f"{ext.name} eylemleri", f"Actions for {ext.name}"),
        )
        card.pack_start(ManagementList.cell(menu, 48), False, False, 0)
        row.add(card)
        return row

    def _select_extension_by_uuid(self, uuid: str) -> None:
        row = self._extension_rows.get(uuid)
        if row is not None:
            self.installed_list.select_row(row)
            if self._narrow_mode:
                self._detail_open = True
                self._sync_detail_layout()

    def _on_switch_toggled(self, _sw: Gtk.Switch, state: bool, uuid: str) -> bool:
        switch = _sw
        switch.set_sensitive(False)

        def worker() -> None:
            try:
                ok, msg = enable_extension(uuid) if state else disable_extension(uuid)
            except Exception as exc:
                ok, msg = False, str(exc)
            GLib.idle_add(finish, ok, msg)

        def finish(ok: bool, msg: str) -> bool:
            switch.set_sensitive(True)
            handler = getattr(switch, "_ds_state_handler", None)
            if handler is not None:
                switch.handler_block(handler)
            switch.set_active(state if ok else not state)
            switch.set_state(state if ok else not state)
            if handler is not None:
                switch.handler_unblock(handler)
            if not ok:
                self._show_banner(msg, "error")
            else:
                for index, extension in enumerate(self.extensions):
                    if extension.uuid == uuid:
                        updated = replace(extension, enabled=state, state="ENABLED" if state else "DISABLED")
                        self.extensions[index] = updated
                        row = self._extension_rows.get(uuid)
                        if row is not None:
                            self._extension_by_row[row] = updated
                        if self._selected_extension and self._selected_extension.uuid == uuid:
                            self._selected_extension = updated
                            self._render_extension_detail(updated)
                        break
            self.history_store.record(category="extensions", action="enable" if state else "disable",
                                      target=uuid, status="success" if ok else "failed", detail=msg)
            return GLib.SOURCE_REMOVE

        threading.Thread(target=worker, daemon=True).start()
        return True

    def _on_open_prefs(self, uuid: str) -> None:
        ok, msg = open_extension_prefs(uuid)
        if not ok:
            self._show_banner(msg, "error")

    def _on_uninstall_clicked(self, ext: ExtensionInfo) -> None:
        dlg = Gtk.MessageDialog(
            transient_for=self.window,
            flags=0,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=self._tr("Kullanıcı Eklentisini Kaldır", "Remove User Extension"),
        )
        dlg.format_secondary_text(
            self._tr(
                f"'{ext.name}' ({ext.uuid}) kullanıcı eklentisi kaldırılsın mı?",
                f"Remove user extension '{ext.name}' ({ext.uuid})?",
            )
        )
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        ok, msg = uninstall_user_extension(ext.uuid)
        self.history_store.record(
            category="extensions",
            action="uninstall",
            target=ext.uuid,
            status="success" if ok else "failed",
            detail=msg,
        )
        self._show_banner(msg, "info" if ok else "error")
        if ok:
            self.reload_async()

    def _run_discover_search(self) -> None:
        query = self.discover_entry.get_text().strip()
        if not query or self._busy:
            return
        self._busy = True
        self.discover_btn.set_sensitive(False)
        self._show_banner(self._tr("Katalog aranıyor...", "Searching catalog..."), "info")

        def worker() -> None:
            try:
                caps = detect_capabilities()
                items = search_extensions(query, shell_version=caps.gnome_shell_version)
                err = ""
            except Exception as exc:
                items = []
                err = str(exc)
            if not self._destroyed:
                GLib.idle_add(self._on_discover_done, items, err)

        threading.Thread(target=worker, daemon=True).start()

    def _on_discover_done(self, items: list[ExtensionCatalogItem], err: str) -> bool:
        if self._destroyed:
            return False
        self._busy = False
        self.discover_btn.set_sensitive(True)
        self._catalog_searched = True
        self._catalog_error = err
        self.catalog_items = items
        self._show_banner("", "info")
        self._render_catalog()
        return False

    def _render_catalog(self) -> None:
        self._clear_box(self.discover_list)
        items = self.catalog_items
        if self._catalog_error:
            self.discover_list.pack_start(
                inline_banner(
                    self._tr("Çevrimiçi kataloğa erişilemedi.", "Could not reach the online catalog."),
                    role="warning", language=self._lang(),
                ),
                False, False, 0,
            )
            details = Gtk.Expander(label=self._tr("Teknik ayrıntılar", "Technical details"))
            details.add(Gtk.Label(label=self._catalog_error, xalign=0, wrap=True, selectable=True))
            self.discover_list.pack_start(details, False, False, 0)
        elif not items:
            if self._catalog_searched:
                title = self._tr("Sonuç bulunamadı", "No results found")
                message = self._tr("Farklı bir arama terimi deneyin.", "Try a different search query.")
            else:
                title = self._tr("Eklenti Keşfet", "Discover Extensions")
                message = self._tr("GNOME Extensions kataloğunda aramak için bir terim girin.",
                                   "Enter a search term to find extensions in the GNOME catalog.")
            self.discover_list.pack_start(
                empty_state(title, message, icon_name="system-search-symbolic"), False, False, 0,
            )
        for item in items[:20]:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.get_style_context().add_class("ds-surface")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            lbl = Gtk.Label(label=item.name, xalign=0, wrap=True)
            lbl.set_tooltip_text(item.uuid)
            lbl.get_style_context().add_class("ds-card-title")
            box.pack_start(lbl, False, False, 0)
            if item.description:
                dlbl = Gtk.Label(label=item.description, xalign=0)
                dlbl.get_style_context().add_class("ds-secondary-text")
                dlbl.set_line_wrap(True)
                dlbl.set_lines(2)
                box.pack_start(dlbl, False, False, 0)
            row.pack_start(box, True, True, 0)
            inst_btn = Gtk.Button(label=self._tr("Kur", "Install"))
            inst_btn.get_style_context().add_class("suggested-action")
            inst_btn.connect("clicked", lambda _b, u=item.uuid: self._install_catalog_item(u))
            row.pack_end(inst_btn, False, False, 0)
            self.discover_list.pack_start(row, False, False, 0)
        self.discover_list.show_all()

    def _install_catalog_item(self, uuid: str) -> None:
        if self._busy:
            return
        self._busy = True
        self._show_banner(self._tr(f"{uuid} kuruluyor...", f"Installing {uuid}..."), "info")

        def worker() -> None:
            try:
                ok, msg = install_extension_by_uuid(uuid)
            except Exception as exc:
                ok, msg = False, str(exc)
            if not self._destroyed:
                GLib.idle_add(self._on_install_done, uuid, ok, msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_install_done(self, uuid: str, ok: bool, msg: str) -> bool:
        self._busy = False
        self.history_store.record(
            category="extensions",
            action="install",
            target=uuid,
            status="success" if ok else "failed",
            detail=msg,
        )
        self._show_banner(msg, "info" if ok else "error")
        if ok:
            self.reload_async()
        return False

    def _render_updates(self) -> None:
        self._clear_box(self.updates_list)
        if not self._supported:
            self.updates_list.pack_start(
                empty_state(
                    self._tr("Uyumluluk doğrulanamadı", "Compatibility could not be verified"),
                    self._tr(
                        "GNOME Shell sürümü algılanmadığı için eklentiler uyumlu kabul edilmedi.",
                        "A GNOME Shell version was not detected, so extensions are not assumed compatible.",
                    ),
                    icon_name="dialog-information-symbolic",
                ), False, False, 0,
            )
            self.updates_list.show_all()
            return
        incompat = [e for e in self.extensions if e.state == "UNKNOWN" or not e.compatible or e.error]
        if not incompat:
            self.updates_list.pack_start(
                empty_state(
                    self._tr("Uyumluluk Sorunu Yok", "No Compatibility Issues"),
                    self._tr(
                        "Kurulu eklentiler mevcut GNOME Shell sürümüyle uyumlu görünüyor.",
                        "Installed extensions appear compatible with the current GNOME Shell version.",
                    ),
                    icon_name="emblem-ok-symbolic",
                ),
                False,
                False,
                0,
            )
        else:
            for ext in incompat:
                self.updates_list.pack_start(
                    inline_banner(
                        f"{ext.name} ({ext.uuid}): {ext.error or ext.state}",
                        role="warning" if not ext.error else "error",
                    ),
                    False,
                    False,
                    0,
                )
        self.updates_list.show_all()

    def refresh_texts(self) -> None:
        self.refresh_btn.set_tooltip_text(self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_accessible().set_name(self._tr("Yenile", "Refresh"))
        self.back_to_extensions.set_label(self._tr("‹ Geri", "‹ Back"))
        self.search_entry.set_placeholder_text(self._tr("Eklenti ara…", "Search extensions…"))
        self.discover_entry.set_placeholder_text(self._tr("GNOME kataloğunda ara…", "Search the GNOME catalog…"))
        self.discover_btn.set_label(self._tr("Ara", "Search"))
        for key, labels in {
            "all": ("Tümü", "All"), "user": ("Kullanıcı", "User"), "system": ("Sistem", "System"),
        }.items():
            self.filter_btns[key].set_label(self._tr(*labels))
        self._render_catalog()
        self.header.set_texts(
            self._tr("GNOME Eklentileri", "GNOME Extensions"),
            self._tr(
                "Kurulu kullanıcı ve sistem eklentilerini yönetin, uyumluluk ve çakışmaları inceleyin.",
                "Manage installed user and system extensions, compatibility, and conflicts.",
            ),
        )
        self.installed_tab_lbl.set_text(self._tr("Kurulu", "Installed"))
        self.discover_tab_lbl.set_text(self._tr("Keşfet", "Discover"))
        self.updates_tab_lbl.set_text(self._tr("Uyumluluk", "Compatibility"))
        if self._has_loaded:
            self._render_installed(self._supported)
            self._render_updates()
