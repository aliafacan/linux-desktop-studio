"""Redesigned Application Inventory page (Faz 6.2)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gtk, Pango

from zorin_ui.gtk3 import empty_state, inline_banner, page_header, resolve_symbolic_icon

from applications import SOURCE_APPIMAGE, SOURCE_APT, SOURCE_FLATPAK, SOURCE_SNAP, UnifiedApplication
from studio.core.app_inventory import (
    export_inventory_json,
    find_sourcedock_command,
    install_scope,
    open_in_sourcedock_details,
    open_sourcedock_updates,
)
from studio.core.atomic_io import atomic_write_text
from studio.ui.components import responsive_flowbox, status_badge


class ApplicationsPageController:
    """Modern read-only Application Inventory with SourceDock handoff."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.selected_app: UnifiedApplication | None = None
        self.filter_source = "all"
        self.search_text = ""
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = responsive_flowbox(spacing=8, max_per_line=4)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.connect("clicked", lambda _b: self.window.reload_applications_async())
        actions.add(self.refresh_btn)

        self.export_btn = Gtk.Button(label=self._tr("Envanteri Dışa Aktar", "Export Inventory"))
        self.export_btn.connect("clicked", self._on_export)
        actions.add(self.export_btn)

        self.sd_updates_btn = Gtk.Button(label=self._tr("SourceDock Güncellemeleri", "SourceDock Updates"))
        self.sd_updates_btn.connect("clicked", lambda _b: open_sourcedock_updates())
        actions.add(self.sd_updates_btn)

        self.header = page_header(
            self._tr("Uygulama Envanteri", "Application Inventory"),
            self._tr(
                "Kurulu uygulamaları, kaynak türlerini ve başlangıç ilişkilerini inceleyin. Paket işlemleri SourceDock'a devredilir.",
                "Inspect installed apps, sources, and startup links. Package operations are delegated to SourceDock.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.error_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.error_box, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Uygulama veya paket kimliği ara...", "Search app or package ID..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, False, False, 0)

        chip_flow = responsive_flowbox(spacing=6, max_per_line=7)
        self.filter_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, tr_l, en_l in (
            ("all", "Tümü", "All"),
            (SOURCE_APT, "APT", "APT"),
            (SOURCE_FLATPAK, "Flatpak", "Flatpak"),
            (SOURCE_SNAP, "Snap", "Snap"),
            (SOURCE_APPIMAGE, "AppImage", "AppImage"),
            ("autostart", "Başlangıçta", "Autostart"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_l, en_l))
            btn.get_style_context().add_class("filter-chip")
            if key == "all":
                btn.set_active(True)
            btn.connect("toggled", self._on_filter_toggled, key)
            chip_flow.add(btn)
            self.filter_buttons[key] = btn
        toolbar.pack_start(chip_flow, False, False, 0)
        self.container.pack_start(toolbar, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.container.pack_start(self.stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_min_content_height(240)
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller.add(self.listbox)
        self.stack.add_named(scroller, "list")

        self.state_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self.state_holder, "state")

        # Detail Panel (shown only when an app is selected)
        self.detail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.detail_card.get_style_context().add_class("kit-card")
        self.detail_card.set_no_show_all(True)

        self.detail_title = Gtk.Label(xalign=0)
        self.detail_title.get_style_context().add_class("kit-section-title")
        self.detail_card.pack_start(self.detail_title, False, False, 0)

        self.detail_meta = Gtk.Label(xalign=0)
        self.detail_meta.set_line_wrap(True)
        self.detail_meta.get_style_context().add_class("dim-label")
        self.detail_card.pack_start(self.detail_meta, False, False, 0)

        detail_actions = responsive_flowbox(spacing=8, max_per_line=4)
        self.launch_btn = Gtk.Button(label=self._tr("Başlat", "Launch"))
        self.launch_btn.connect("clicked", self._on_launch_app)
        detail_actions.add(self.launch_btn)

        self.sd_details_btn = Gtk.Button(label=self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"))
        self.sd_details_btn.get_style_context().add_class("suggested-action")
        self.sd_details_btn.connect("clicked", self._on_sourcedock_details)
        detail_actions.add(self.sd_details_btn)

        self.sd_remove_btn = Gtk.Button(label=self._tr("SourceDock ile Kaldır", "Uninstall in SourceDock"))
        self.sd_remove_btn.connect("clicked", self._on_sourcedock_uninstall)
        detail_actions.add(self.sd_remove_btn)

        self.detail_card.pack_start(detail_actions, False, False, 0)
        self.container.pack_start(self.detail_card, False, False, 0)

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Uygulama Envanteri", "Application Inventory"),
            self._tr(
                "Kurulu uygulamaları, kaynak türlerini ve başlangıç ilişkilerini inceleyin. Paket işlemleri SourceDock'a devredilir.",
                "Inspect installed apps, sources, and startup links. Package operations are delegated to SourceDock.",
            ),
        )
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.export_btn.set_label(self._tr("Envanteri Dışa Aktar", "Export Inventory"))
        self.sd_updates_btn.set_label(self._tr("SourceDock Güncellemeleri", "SourceDock Updates"))
        self.search_entry.set_placeholder_text(self._tr("Uygulama veya paket kimliği ara...", "Search app or package ID..."))
        self.launch_btn.set_label(self._tr("Başlat", "Launch"))
        self.sd_details_btn.set_label(self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"))
        self.sd_remove_btn.set_label(self._tr("SourceDock ile Kaldır", "Uninstall in SourceDock"))
        self.render()

    def _autostart_names(self) -> set[str]:
        return {e.filename for e in getattr(self.window.startup_page, "entries", []) if e.enabled}

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().casefold()
        self.render()

    def _on_filter_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if not hasattr(self, "listbox"):
            return
        if not button.get_active():
            if self.filter_source == key:
                button.set_active(True)
            return
        self.filter_source = key
        for ok, ob in self.filter_buttons.items():
            if ok != key and ob.get_active():
                ob.set_active(False)
        self.render()

    def render(self) -> None:
        sd_cmd = find_sourcedock_command()
        self.sd_updates_btn.set_sensitive(bool(sd_cmd))

        for child in self.error_box.get_children():
            self.error_box.remove(child)
        errs = getattr(self.window, "application_provider_errors", [])
        if errs:
            self.error_box.pack_start(
                inline_banner("; ".join(errs), role="warning", language=self._lang()),
                False,
                False,
                0,
            )
            self.error_box.show_all()

        for child in self.state_holder.get_children():
            self.state_holder.remove(child)

        if self.window.applications_loading:
            self.detail_card.hide()
            self.state_holder.pack_start(
                empty_state(
                    self._tr("Uygulama envanteri yükleniyor…", "Loading application inventory…"),
                    self._tr("Kurulu paket ve masaüstü kaynakları taranıyor.", "Scanning installed packages and desktop entries."),
                    icon_name="emblem-synchronizing-symbolic",
                ),
                True,
                True,
                0,
            )
            self.state_holder.show_all()
            self.stack.set_visible_child_name("state")
            return

        apps = list(self.window.applications)
        if not apps:
            self.detail_card.hide()
            self.state_holder.pack_start(
                empty_state(
                    self._tr("Kurulu uygulama bulunamadı", "No installed applications found"),
                    self._tr("Sağlayıcıları yeniden taramak için Yenile'ye tıklayın.", "Click Refresh to rescan application providers."),
                    icon_name="view-app-grid-symbolic",
                ),
                True,
                True,
                0,
            )
            self.state_holder.show_all()
            self.stack.set_visible_child_name("state")
            return

        auto_names = self._autostart_names()
        filtered = []
        for app in apps:
            desk_name = Path(app.desktop_file).name if app.desktop_file else ""
            is_auto = bool(desk_name and desk_name in auto_names)
            if self.filter_source == "autostart" and not is_auto:
                continue
            if self.filter_source not in {"all", "autostart"} and app.source != self.filter_source:
                continue
            if self.search_text:
                hay = f"{app.name} {app.package_name} {app.id} {app.source}".casefold()
                if self.search_text not in hay:
                    continue
            filtered.append((app, is_auto))

        if not filtered:
            self.detail_card.hide()
            self.state_holder.pack_start(
                empty_state(
                    self._tr("Eşleşen uygulama yok", "No matching applications"),
                    self._tr("Arama metnini veya kaynak filtresini değiştirin.", "Adjust the search query or source filter."),
                    icon_name="system-search-symbolic",
                ),
                True,
                True,
                0,
            )
            self.state_holder.show_all()
            self.stack.set_visible_child_name("state")
            return

        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.selected_app = None
        self.detail_card.hide()

        for app, is_auto in filtered:
            row = Gtk.ListBoxRow()
            row._app_item = app  # type: ignore[attr-defined]
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            hbox.set_margin_top(6)
            hbox.set_margin_bottom(6)
            hbox.set_margin_start(8)
            hbox.set_margin_end(8)

            icon = self._build_app_icon(app.icon)
            hbox.pack_start(icon, False, False, 0)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            name_lbl = Gtk.Label(label=app.name, xalign=0)
            name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            col.pack_start(name_lbl, False, False, 0)

            scope_str = self._tr("Kullanıcı", "User") if install_scope(app) == "user" else self._tr("Sistem", "System")
            pkg_str = app.package_name or app.id
            sub = Gtk.Label(label=f"{pkg_str} • {scope_str}", xalign=0)
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            sub.get_style_context().add_class("dim-label")
            col.pack_start(sub, False, False, 0)
            hbox.pack_start(col, True, True, 0)

            if is_auto:
                hbox.pack_end(status_badge(self._tr("Başlangıçta", "Autostart"), role="success"), False, False, 0)
            if app.version:
                ver_lbl = Gtk.Label(label=app.version)
                ver_lbl.get_style_context().add_class("dim-label")
                hbox.pack_end(ver_lbl, False, False, 0)
            hbox.pack_end(status_badge(app.source.upper(), role="info"), False, False, 0)

            row.add(hbox)
            self.listbox.add(row)

        self.listbox.show_all()
        self.stack.set_visible_child_name("list")

    def _build_app_icon(self, icon_name: str) -> Gtk.Image:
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

    def _is_narrow_window(self) -> bool:
        get_size = getattr(self.window, "get_size", None)
        if callable(get_size):
            try:
                return int(get_size()[0]) < 1000
            except Exception:
                return False
        return False

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_app = getattr(row, "_app_item", None) if row is not None else None
        if self.selected_app is None:
            self.detail_card.hide()
            return
        app = self.selected_app
        sd_ok = bool(find_sourcedock_command())
        meta_text = (
            f"{self._tr('Paket', 'Package')}: {app.package_name or app.id}  •  "
            f"{self._tr('Sürüm', 'Version')}: {app.version or '—'}\n"
            f"{self._tr('Masaüstü Dosyası', 'Desktop File')}: {app.desktop_file or '—'}\n"
            f"{self._tr('Kurulum Yolu', 'Install Path')}: {app.install_path or '—'}"
        )
        if self._is_narrow_window():
            self.detail_card.hide()
            self._show_detail_dialog(app, meta_text, sd_ok)
            return

        self.detail_title.set_text(f"{app.name} ({app.source.upper()})")
        self.detail_meta.set_text(meta_text)
        self.launch_btn.set_sensitive(bool(app.executable))
        self.sd_details_btn.set_sensitive(sd_ok)
        self.sd_remove_btn.set_sensitive(sd_ok)
        self.detail_card.set_no_show_all(False)
        self.detail_card.show_all()

    def _show_detail_dialog(self, app: UnifiedApplication, meta_text: str, sd_ok: bool) -> None:
        dialog = Gtk.Dialog(
            title=f"{app.name} ({app.source.upper()})",
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dialog.set_default_size(460, 260)
        area = dialog.get_content_area()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)
        lbl = Gtk.Label(label=meta_text, xalign=0)
        lbl.set_line_wrap(True)
        lbl.set_selectable(True)
        box.pack_start(lbl, True, True, 0)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_launch = Gtk.Button(label=self._tr("Başlat", "Launch"))
        b_launch.set_sensitive(bool(app.executable))
        b_launch.connect("clicked", self._on_launch_app)
        b_det = Gtk.Button(label=self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"))
        b_det.get_style_context().add_class("suggested-action")
        b_det.set_sensitive(sd_ok)
        b_det.connect("clicked", self._on_sourcedock_details)
        b_rem = Gtk.Button(label=self._tr("SourceDock ile Kaldır", "Uninstall via SourceDock"))
        b_rem.get_style_context().add_class("destructive-action")
        b_rem.set_sensitive(sd_ok)
        b_rem.connect("clicked", self._on_sourcedock_uninstall)
        actions.pack_start(b_launch, False, False, 0)
        actions.pack_start(b_det, False, False, 0)
        actions.pack_start(b_rem, False, False, 0)
        box.pack_start(actions, False, False, 0)
        area.pack_start(box, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _on_launch_app(self, _btn: Gtk.Button) -> None:
        if self.selected_app and self.selected_app.executable:
            subprocess.Popen(
                [self.selected_app.executable],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _on_sourcedock_details(self, _btn: Gtk.Button) -> None:
        if self.selected_app is not None:
            open_in_sourcedock_details(self.selected_app)

    def _on_sourcedock_uninstall(self, _btn: Gtk.Button) -> None:
        if self.selected_app is None:
            return
        cmd = find_sourcedock_command()
        if not cmd:
            return
        target = Path(self.selected_app.desktop_file).name if self.selected_app.desktop_file else (self.selected_app.package_name or self.selected_app.id)
        subprocess.Popen(
            [*cmd, "--uninstall", target],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _on_export(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title=self._tr("Envanteri Dışa Aktar", "Export Inventory"),
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        dialog.set_current_name("zorin-applications-inventory.json")
        if dialog.run() == Gtk.ResponseType.OK:
            target = dialog.get_filename()
            if target:
                payload = export_inventory_json(
                    self.window.applications,
                    autostart_desktop_names=self._autostart_names(),
                )
                atomic_write_text(Path(target), payload, mode=0o644)
        dialog.destroy()
