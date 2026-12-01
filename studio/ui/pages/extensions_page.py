"""GNOME Extensions Manager page controller (Faz 4 / Section 4)."""

from __future__ import annotations

import subprocess
import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner, page_header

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
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def cleanup(self) -> None:
        self._destroyed = True

    def _build_ui(self) -> None:
        actions = compact_toolbar()
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = page_header(
            self._tr("GNOME Eklentileri", "GNOME Extensions"),
            self._tr(
                "Kurulu kullanıcı ve sistem eklentilerini yönetin, uyumluluk ve çakışmaları inceleyin.",
                "Manage installed user and system extensions, compatibility, and conflicts.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_slot, False, False, 0)

        self.notebook = Gtk.Notebook(scrollable=True)
        self.notebook.set_vexpand(True)
        self.container.pack_start(self.notebook, True, True, 0)

        # Tab 1: Installed
        installed_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        installed_tab.set_margin_top(10)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        toolbar.get_style_context().add_class("studio-search-surface")
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Eklenti adı veya UUID ara...", "Search extension name or UUID..."))
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, False, False, 0)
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

        self.installed_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        installed_tab.pack_start(self.installed_list, True, True, 0)
        self.installed_tab_lbl = Gtk.Label(label=self._tr("Kurulu", "Installed"))
        self.notebook.append_page(installed_tab, self.installed_tab_lbl)

        # Tab 2: Discover
        discover_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        discover_tab.set_margin_top(10)
        disc_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        disc_bar.get_style_context().add_class("studio-search-surface")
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
        discover_tab.pack_start(self.discover_list, True, True, 0)
        self.discover_tab_lbl = Gtk.Label(label=self._tr("Keşfet", "Discover"))
        self.notebook.append_page(discover_tab, self.discover_tab_lbl)

        # Tab 3: Updates & Compatibility
        updates_tab = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        updates_tab.set_margin_top(10)
        self.updates_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.updates_list.set_margin_top(6)
        updates_tab.pack_start(self.updates_list, True, True, 0)
        self.updates_tab_lbl = Gtk.Label(label=self._tr("Uyumluluk", "Compatibility"))
        self.notebook.append_page(updates_tab, self.updates_tab_lbl)
        self._render_catalog()

    def _clear_box(self, box: Gtk.Box) -> None:
        for child in box.get_children():
            box.remove(child)

    def _show_banner(self, text: str, level: str = "info") -> None:
        self._clear_box(self.banner_slot)
        if text:
            self.banner_slot.pack_start(inline_banner(text, role=level, language=self._lang()), False, False, 0)
            self.banner_slot.show_all()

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
        self._clear_box(self.installed_list)
        if self._busy and not self._has_loaded:
            self.installed_list.pack_start(
                empty_state(
                    self._tr("Eklentiler yükleniyor…", "Loading extensions…"),
                    self._tr("GNOME Shell eklentileri taranıyor.", "Scanning installed GNOME Shell extensions."),
                    icon_name="emblem-synchronizing-symbolic",
                ), False, False, 0,
            )
            self.installed_list.show_all()
            return
        if not supported and not self.extensions:
            self.installed_list.pack_start(
                empty_state(
                    self._tr("GNOME Eklentileri Kullanılamıyor", "GNOME Extensions Unavailable"),
                    self._tr(
                        "Bu oturumda GNOME Shell veya gnome-extensions aracı algılanmadı.",
                        "GNOME Shell or gnome-extensions CLI was not detected in this session.",
                    ),
                    icon_name="dialog-information-symbolic",
                ),
                False,
                False,
                0,
            )
            self.installed_list.show_all()
            return

        conflicts = detect_extension_conflicts(self.extensions)
        for cw in conflicts:
            self.installed_list.pack_start(
                inline_banner(f"{cw.message} ({', '.join(cw.uuids)})", role="warning"),
                False,
                False,
                0,
            )

        filtered = [
            e
            for e in self.extensions
            if (self.scope_filter == "all" or e.scope == self.scope_filter)
            and (not self.search_query or self.search_query in e.name.lower() or self.search_query in e.uuid.lower())
        ]
        if not filtered:
            self.installed_list.pack_start(
                empty_state(
                    self._tr("Eşleşen eklenti yok", "No matching extensions") if self.extensions else
                    self._tr("Kurulu eklenti yok", "No installed extensions"),
                    self._tr("Arama veya kapsam filtresini temizleyin.", "Clear the search or scope filter.") if self.extensions else "",
                    icon_name="application-x-addon-symbolic",
                ),
                False,
                False,
                0,
            )
            self.installed_list.show_all()
            return

        for ext in filtered:
            self.installed_list.pack_start(self._build_extension_row(ext), False, False, 0)
        self.installed_list.show_all()

    def _build_extension_row(self, ext: ExtensionInfo) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        card.get_style_context().add_class("studio-detail-panel")
        card.set_margin_top(2)
        card.set_margin_bottom(2)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = Gtk.Label(label=ext.name, xalign=0)
        name_lbl.get_style_context().add_class("kit-card-title")
        name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        title_row.pack_start(name_lbl, False, False, 0)

        scope_lbl = self._tr("Kullanıcı", "User") if ext.scope == "user" else self._tr("Sistem", "System")
        title_row.pack_start(status_badge(scope_lbl, "info" if ext.scope == "user" else "neutral"), False, False, 0)
        if not ext.compatible:
            title_row.pack_start(status_badge(self._tr("Uyumsuz", "Incompatible"), "warning"), False, False, 0)
        if ext.error:
            title_row.pack_start(status_badge(self._tr("Hata", "Error"), "error"), False, False, 0)
        info_box.pack_start(title_row, False, False, 0)

        if ext.description:
            desc_lbl = Gtk.Label(label=ext.description, xalign=0)
            desc_lbl.get_style_context().add_class("kit-muted")
            desc_lbl.set_line_wrap(True)
            desc_lbl.set_lines(2)
            desc_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            info_box.pack_start(desc_lbl, False, False, 0)

        # Keep the installed list scannable: UUID/path and secondary actions
        # are technical details, available without competing with the toggle.
        detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        meta_lbl = Gtk.Label(label=f"{ext.uuid}  •  v{ext.version or '?'}", xalign=0)
        meta_lbl.get_style_context().add_class("kit-caption")
        meta_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        detail_box.pack_start(meta_lbl, False, False, 0)

        ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if ext.has_prefs:
            prefs_btn = Gtk.Button(label=self._tr("Ayarlar", "Preferences"))
            prefs_btn.connect("clicked", lambda _b, u=ext.uuid: self._on_open_prefs(u))
            ctrl_box.pack_start(prefs_btn, False, False, 0)
        folder_btn = Gtk.Button(label=self._tr("Klasör", "Folder"))
        folder_btn.connect("clicked", lambda _b, p=ext.path: subprocess.Popen(["xdg-open", p]))
        ctrl_box.pack_start(folder_btn, False, False, 0)
        if ext.scope == "user":
            rm_btn = Gtk.Button(label=self._tr("Kaldır", "Remove"))
            rm_btn.get_style_context().add_class("destructive-action")
            rm_btn.connect("clicked", lambda _b, e=ext: self._on_uninstall_clicked(e))
            ctrl_box.pack_start(rm_btn, False, False, 0)
        detail_box.pack_start(ctrl_box, False, False, 0)
        details = Gtk.Expander(label=self._tr("Teknik ayrıntılar", "Technical details"))
        details.set_expanded(False)
        details.add(detail_box)
        info_box.pack_start(details, False, False, 0)

        card.pack_start(info_box, True, True, 0)

        sw = Gtk.Switch(valign=Gtk.Align.CENTER)
        sw.get_accessible().set_name(self._tr(f'{ext.name} eklentisi', f'{ext.name} extension'))
        sw.set_tooltip_text(self._tr("Eklentiyi etkinleştir veya devre dışı bırak", "Enable or disable extension"))
        sw.set_active(ext.enabled)
        sw.connect("state-set", self._on_switch_toggled, ext.uuid)
        card.pack_end(sw, False, False, 0)
        return card

    def _on_switch_toggled(self, _sw: Gtk.Switch, state: bool, uuid: str) -> bool:
        ok, msg = enable_extension(uuid) if state else disable_extension(uuid)
        self.history_store.record(
            category="extensions",
            action="enable" if state else "disable",
            target=uuid,
            status="success" if ok else "failed",
            detail=msg,
        )
        if not ok:
            self._show_banner(msg, "error")
        return False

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
            row.get_style_context().add_class("kit-card")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            lbl = Gtk.Label(label=item.name, xalign=0, wrap=True)
            lbl.set_tooltip_text(item.uuid)
            lbl.get_style_context().add_class("kit-card-title")
            box.pack_start(lbl, False, False, 0)
            if item.description:
                dlbl = Gtk.Label(label=item.description, xalign=0)
                dlbl.get_style_context().add_class("kit-muted")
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
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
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
