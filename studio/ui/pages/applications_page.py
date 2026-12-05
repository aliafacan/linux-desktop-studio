"""Redesigned Application Inventory page (Faz 6.2)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

from functools import lru_cache
from pathlib import Path
import subprocess
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, inline_banner, resolve_symbolic_icon

from applications import SOURCE_APPIMAGE, SOURCE_APT, SOURCE_FLATPAK, SOURCE_SNAP, UnifiedApplication
from studio.core.app_inventory import (
    export_inventory_json,
    install_scope,
    desktop_id_for_app,
)
from studio.core.atomic_io import atomic_write_text
from studio.ui.components import compact_button, compact_toolbar, responsive_flowbox, status_badge
from studio.ui.presentation import (
    ContextActionMenu,
    ManagementColumn,
    ManagementList,
    OverflowMenuButton,
    StudioPageHeader,
    bind_row_context_menu,
    copy_to_clipboard,
)

_SOURCE_LABELS = {SOURCE_APT: "APT", SOURCE_FLATPAK: "Flatpak", SOURCE_SNAP: "Snap", SOURCE_APPIMAGE: "AppImage"}


@lru_cache(maxsize=1024)
def _desktop_name(path: str, language: str, fallback: str) -> str:
    if not path:
        return fallback
    entry = GLib.KeyFile()
    try:
        entry.load_from_file(path, GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        return entry.get_locale_string("Desktop Entry", "Name", language) or fallback
    except GLib.Error:
        return fallback


class ApplicationsPageController:
    """Modern read-only Application Inventory with SourceDock handoff."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.selected_app: UnifiedApplication | None = None
        self.filter_source = "all"
        self.search_text = ""
        self._sort_key: str | None = None
        self._sort_descending = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        self.refresh_btn = compact_button("", "view-refresh-symbolic")
        self.refresh_btn.connect("clicked", self._on_refresh)
        self.export_btn = compact_button(self._tr("Dışa Aktar", "Export"), "document-save-as-symbolic")
        self.export_btn.connect("clicked", self._on_export)
        self.sd_updates_btn = compact_button(self._tr("SourceDock Güncellemeleri", "SourceDock Updates"),
                                             "software-update-available-symbolic")
        self.sd_updates_btn.connect("clicked", lambda _b: self.window.request_sourcedock("updates"))
        actions = compact_toolbar(self.refresh_btn, self.export_btn, self.sd_updates_btn)

        self.header = StudioPageHeader(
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

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.filter_toolbar = toolbar
        toolbar.get_style_context().add_class("ds-surface")
        toolbar.set_margin_top(2)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Uygulama veya paket kimliği ara...", "Search app or package ID..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        toolbar.pack_start(self.search_entry, True, True, 0)

        # Keep source filters in one compact toolbar.  A wrapping FlowBox has
        # an unconstrained natural height (one row per chip) and can enlarge
        # the enclosing notebook before the viewport receives a width.
        chip_flow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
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

        self.split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.split.set_vexpand(True)
        self.split.connect("size-allocate", self._on_split_allocate)
        self.responsive = Gtk.Stack()
        self.responsive.set_homogeneous(False)
        self.responsive.set_vhomogeneous(False)
        self.container.pack_start(self.responsive, True, True, 0)
        wide_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        wide_box.pack_start(self.split, True, True, 0)
        self.responsive.add_named(wide_box, "wide")
        self.mobile_stack = Gtk.Stack()
        self.mobile_stack.set_homogeneous(False)
        self.mobile_stack.set_vhomogeneous(False)
        self.mobile_list_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.mobile_detail_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.mobile_detail_scroll = Gtk.ScrolledWindow()
        self.mobile_detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.mobile_detail_scroll.set_min_content_height(1)
        self.mobile_detail_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.mobile_detail_scroll.add(self.mobile_detail_host)
        self.mobile_back = Gtk.Button(
            label=self._tr("Uygulama listesine dön", "Back to applications"),
            image=Gtk.Image.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.BUTTON),
        )
        self.mobile_back.set_halign(Gtk.Align.START)
        self.mobile_back.connect("clicked", lambda _button: self._show_mobile_list())
        self.mobile_detail_page.pack_start(self.mobile_back, False, False, 0)
        self.mobile_detail_page.pack_start(self.mobile_detail_scroll, True, True, 0)
        self.mobile_stack.add_named(self.mobile_list_page, "list")
        self.mobile_stack.add_named(self.mobile_detail_page, "detail")
        self.responsive.add_named(self.mobile_stack, "mobile")

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)

        scroller = Gtk.ScrolledWindow()
        self.list_scroller = scroller
        scroller.set_min_content_height(240)
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._on_row_selected)
        self.listbox.connect("row-activated", self._on_row_activated)
        self._context_menu = ContextActionMenu(self.listbox)
        bind_row_context_menu(
            self.listbox,
            self._context_menu,
            lambda r: self._app_context_items(getattr(r, "_app_item", None))
            if getattr(r, "_app_item", None) is not None
            else [],
        )
        self.management_list = ManagementList(
            (
                ManagementColumn(self._tr("Uygulama", "Application"), 0, True),
                ManagementColumn(self._tr("Kaynak", "Source"), 88, False, False),
                ManagementColumn(self._tr("Kapsam", "Scope"), 82, False, False),
                ManagementColumn(self._tr("Sürüm", "Version"), 104, False, False),
                ManagementColumn(self._tr("İşlemler", "Actions"), 52, False, False),
            ),
            self.listbox,
        )
        scroller.add(self.management_list)
        self.management_list.set_sort_handler(self._on_sort)
        self.stack.add_named(scroller, "list")

        self.state_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self.state_holder, "state")

        # Detail Panel (shown only when an app is selected)
        self.detail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.detail_card.get_style_context().add_class("ds-surface")
        self.detail_card.set_margin_start(12)
        self.detail_card.set_margin_end(2)
        self.detail_card.set_margin_top(2)
        self.detail_card.set_margin_bottom(2)

        detail_identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.detail_icon = Gtk.Image.new_from_icon_name("application-x-executable-symbolic", Gtk.IconSize.DIALOG)
        self.detail_icon.set_pixel_size(32)
        detail_identity.pack_start(self.detail_icon, False, False, 0)
        detail_labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.detail_title = Gtk.Label(xalign=0)
        self.detail_title.get_style_context().add_class("ds-section-title")
        detail_labels.pack_start(self.detail_title, False, False, 0)

        self.detail_summary = Gtk.Label(xalign=0, wrap=True)
        self.detail_summary.get_style_context().add_class("dim-label")
        detail_labels.pack_start(self.detail_summary, False, False, 0)
        detail_identity.pack_start(detail_labels, True, True, 0)
        self.detail_card.pack_start(detail_identity, False, False, 0)
        self.detail_meta = Gtk.Label(xalign=0)
        self.detail_meta.set_line_wrap(True)
        self.detail_meta.get_style_context().add_class("dim-label")
        self.detail_technical = Gtk.Expander()
        self.detail_technical.add(self.detail_meta)
        self.detail_card.pack_start(self.detail_technical, False, False, 0)

        detail_actions = responsive_flowbox(spacing=6, max_per_line=5)
        detail_actions.set_min_children_per_line(5)
        self.launch_btn = compact_button(self._tr("Başlat", "Launch"), "media-playback-start-symbolic")
        self.launch_btn.connect("clicked", self._on_launch_app)
        detail_actions.add(self.launch_btn)

        self.sd_details_btn = compact_button(self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"), "dialog-information-symbolic")
        self.sd_details_btn.get_style_context().add_class("suggested-action")
        self.sd_details_btn.connect("clicked", self._on_sourcedock_details)
        detail_actions.add(self.sd_details_btn)

        self.permissions_btn = compact_button("", "security-high-symbolic")
        self.permissions_btn.set_no_show_all(True)
        self.permissions_btn.connect("clicked", self._on_view_permissions)
        detail_actions.add(self.permissions_btn)
        self.permissions_btn.get_parent().set_no_show_all(True)

        self.startup_btn = compact_button("", "system-run-symbolic")
        self.startup_btn.set_no_show_all(True)
        self.startup_btn.connect("clicked", lambda _b: self.window.open_startup_for_app(self.selected_app))
        detail_actions.add(self.startup_btn)
        self.startup_btn.get_parent().set_no_show_all(True)

        self.sd_remove_btn = compact_button(self._tr("SourceDock ile Kaldır", "Uninstall in SourceDock"), "user-trash-symbolic")
        self.sd_remove_btn.get_style_context().add_class("destructive-action")
        self.sd_remove_btn.connect("clicked", self._on_sourcedock_uninstall)
        detail_actions.add(self.sd_remove_btn)

        self.detail_card.pack_start(detail_actions, False, False, 0)
        detail_actions.set_no_show_all(True)
        detail_actions.hide()
        self.detail_actions = detail_actions
        compact_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.detail_launch_btn = Gtk.Button(label=self._tr("Başlat", "Launch"))
        self.detail_launch_btn.connect("clicked", self._on_launch_app)
        compact_bar.pack_start(self.detail_launch_btn, False, False, 0)
        self.detail_overflow = OverflowMenuButton(
            tooltip=self._tr("Uygulama işlemleri", "Application actions"),
        )
        compact_bar.pack_start(self.detail_overflow, False, False, 0)
        self.detail_card.pack_start(compact_bar, False, False, 0)
        self._detail_action_labels = {
            self.launch_btn: self._tr("Başlat", "Launch"),
            self.sd_details_btn: self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"),
            self.permissions_btn: self._tr("Flatpak İzinleri", "Flatpak Permissions"),
            self.startup_btn: self._tr("Başlangıç ayarları", "Startup settings"),
            self.sd_remove_btn: self._tr("SourceDock ile Kaldır", "Uninstall in SourceDock"),
        }
        self.split.pack1(self.stack, True, False)
        self.split.pack2(self.detail_card, True, False)
        self.detail_card.show_all()
        self.detail_card.set_no_show_all(True)
        self.detail_card.hide()
        self._mobile_mode = False
        self._detail_requested = False
        self._set_mobile_mode(False)

    def _show_mobile_list(self) -> None:
        self._detail_requested = False
        self.mobile_stack.set_visible_child_name("list")
        self.filter_toolbar.show()

    def _show_mobile_detail(self) -> None:
        self._detail_requested = True
        self.mobile_stack.set_visible_child_name("detail")
        self.filter_toolbar.hide()

    def _set_mobile_mode(self, narrow: bool) -> None:
        if narrow == self._mobile_mode and self.responsive.get_visible_child_name() == ("mobile" if narrow else "wide"):
            return
        if narrow:
            self.list_scroller.set_min_content_height(120)
            self.list_scroller.set_min_content_height(120)
            for button, label in self._detail_action_labels.items():
                button.set_tooltip_text(label)
                button.set_label("")
                button.set_size_request(36, 36)
            # Keep the compact mobile detail header readable and avoid
            # ellipsizing the page title into an unusable fragment.
            self.header.title_label.set_text(self._tr("Uygulamalar", "Applications"))
            self.header.title_label.set_tooltip_text(self._tr("Uygulama Envanteri", "Application Inventory"))
            self.detail_card.set_valign(Gtk.Align.START)
            self.detail_card.set_vexpand(False)
            if self.stack.get_parent() is not None:
                self.stack.get_parent().remove(self.stack)
            if self.detail_card.get_parent() is not None:
                self.detail_card.get_parent().remove(self.detail_card)
            self.mobile_list_page.pack_start(self.stack, True, True, 0)
            self.mobile_detail_host.pack_start(self.detail_card, False, False, 0)
            self.responsive.set_visible_child_name("mobile")
            if self.selected_app is not None:
                self._show_mobile_detail()
            else:
                self._show_mobile_list()
        else:
            self.list_scroller.set_min_content_height(240)
            for button, label in self._detail_action_labels.items():
                button.set_label(label)
                button.set_size_request(-1, -1)
            self.header.title_label.set_tooltip_text(None)
            self.detail_card.set_vexpand(False)
            self.detail_card.set_valign(Gtk.Align.START)
            if self.stack.get_parent() is not None:
                self.stack.get_parent().remove(self.stack)
            if self.detail_card.get_parent() is not None:
                self.detail_card.get_parent().remove(self.detail_card)
            self.split.pack1(self.stack, True, False)
            self.split.pack2(self.detail_card, True, False)
            self.responsive.set_visible_child_name("wide")
        self._mobile_mode = narrow

    def sync_responsive_mode(self, width: int) -> None:
        """Switch list/detail without allowing the hidden wide pane to size the window."""
        if width > 0 and hasattr(self, "filter_toolbar"):
            tb_orient = Gtk.Orientation.HORIZONTAL if width >= 820 else Gtk.Orientation.VERTICAL
            if self.filter_toolbar.get_orientation() != tb_orient:
                self.filter_toolbar.set_orientation(tb_orient)
        self._set_mobile_mode(width < 700)

    def _on_split_allocate(self, _widget: Gtk.Widget, allocation: Gtk.Allocation) -> None:
        """Use the same master/detail proportions as Extensions at usable widths."""
        if allocation is None or allocation.width <= 0:
            return
        narrow = allocation.width < 700
        self._set_mobile_mode(narrow)
        if not narrow and abs(allocation.width - getattr(self, "_last_split_width", 0)) > 100:
            pos = max(360, min(int(allocation.width * 0.57), allocation.width - 300))
            self.split.set_position(pos)
            self._last_split_width = allocation.width

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Uygulama Envanteri", "Application Inventory"),
            self._tr(
                "Kurulu uygulamaları, kaynak türlerini ve başlangıç ilişkilerini inceleyin. Paket işlemleri SourceDock'a devredilir.",
                "Inspect installed apps, sources, and startup links. Package operations are delegated to SourceDock.",
            ),
        )
        if self._mobile_mode:
            self.header.title_label.set_text(self._tr("Uygulamalar", "Applications"))
            self.header.title_label.set_tooltip_text(self._tr("Uygulama Envanteri", "Application Inventory"))
        refresh = self._tr("Uygulamaları yenile", "Refresh applications")
        self.refresh_btn.set_tooltip_text(refresh)
        self.refresh_btn.get_accessible().set_name(refresh)
        self.startup_btn.set_label(self._tr("Başlangıç ayarları", "Startup settings"))
        self.detail_technical.set_label(self._tr("Teknik ayrıntılar", "Technical details"))
        self.export_btn.set_label(self._tr("Dışa Aktar", "Export"))
        self.sd_updates_btn.set_label(self._tr("SourceDock Güncellemeleri", "SourceDock Updates"))
        self.search_entry.set_placeholder_text(self._tr("Uygulama veya paket kimliği ara...", "Search app or package ID..."))
        self.launch_btn.set_label(self._tr("Başlat", "Launch"))
        self.permissions_btn.set_label(self._tr("Flatpak İzinleri", "Flatpak Permissions"))
        self.filter_buttons["all"].set_label(self._tr("Tümü", "All"))
        self.filter_buttons["autostart"].set_label(self._tr("Başlangıçta", "Autostart"))
        self.sd_details_btn.set_label(self._tr("SourceDock'ta Ayrıntılar", "Details in SourceDock"))
        self.sd_remove_btn.set_label(self._tr("SourceDock ile Kaldır", "Uninstall in SourceDock"))
        if self._mobile_mode:
            for button, label in self._detail_action_labels.items():
                button.set_tooltip_text(label)
                button.set_label("")
        self.render()

    def _on_refresh(self, _button: Gtk.Button) -> None:
        _desktop_name.cache_clear()
        self.window.reload_applications_async()

    def _name(self, app: UnifiedApplication) -> str:
        return _desktop_name(app.desktop_file, self._lang(), app.name)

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
        for child in self.error_box.get_children():
            self.error_box.remove(child)
        errs = getattr(self.window, "application_provider_errors", [])
        if errs:
            self.error_box.pack_start(
                inline_banner(
                    self._tr("Bazı uygulama kaynakları okunamadı.", "Some application sources could not be read."),
                    role="warning", language=self._lang(),
                ),
                False, False, 0,
            )
            details = Gtk.Expander(label=self._tr("Kaynak ayrıntıları", "Source details"))
            details.add(Gtk.Label(label="\n".join(errs), xalign=0, wrap=True, selectable=True))
            self.error_box.pack_start(details, False, False, 0)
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
                hay = f"{self._name(app)} {app.name} {app.package_name} {app.id} {app.source}".casefold()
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

        if self._sort_key is not None:
            def sort_value(item):
                app, is_auto = item
                if self._sort_key == "source":
                    return app.source.casefold()
                if self._sort_key == "scope":
                    return install_scope(app)
                if self._sort_key == "version":
                    return tuple(int(part) if part.isdigit() else part.casefold() for part in (app.version or "").replace("-", ".").split("."))
                return self._name(app).casefold()
            filtered.sort(key=sort_value, reverse=self._sort_descending)

        selected_id = self.selected_app.id if self.selected_app else None
        selected_row = None
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.selected_app = None
        self.detail_card.hide()

        for app, is_auto in filtered:
            row = Gtk.ListBoxRow()
            row.get_style_context().add_class("ds-management-row")
            row._app_item = app  # type: ignore[attr-defined]
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            icon = self._build_app_icon(app.icon)
            hbox.pack_start(icon, False, False, 0)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            name_lbl = Gtk.Label(label=self._name(app), xalign=0)
            name_lbl.get_style_context().add_class("ds-card-title")
            name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            col.pack_start(name_lbl, False, False, 0)

            scope_str = self._tr("Kullanıcı", "User") if install_scope(app) == "user" else self._tr("Sistem", "System")
            pkg_str = app.package_name or app.id
            name_lbl.set_tooltip_text(pkg_str)
            hbox.pack_start(col, True, True, 0)

            source = _SOURCE_LABELS.get(app.source, app.source)
            hbox.pack_start(ManagementList.cell(status_badge(source, role="neutral"), 88), False, False, 0)
            scope_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            scope_box.set_size_request(82, -1)
            scope_box.pack_start(status_badge(scope_str, role="neutral"), False, False, 0)
            if is_auto:
                scope_box.pack_start(status_badge(self._tr("Başlangıçta", "Autostart"), role="success"), False, False, 0)
            hbox.pack_start(scope_box, False, False, 0)
            ver_lbl = Gtk.Label(label=app.version or "—", xalign=0)
            ver_lbl.get_style_context().add_class("dim-label")
            ver_lbl.set_max_width_chars(14)
            ver_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            hbox.pack_start(ManagementList.cell(ver_lbl, 104), False, False, 0)

            row.add(hbox)
            hbox.pack_start(
                ManagementList.cell(OverflowMenuButton(
                    self._app_context_items(app),
                    tooltip=self._tr("Uygulama işlemleri", "Application actions"),
                    accessible_name=self._tr(f"{self._name(app)} işlemleri", f"Actions for {self._name(app)}"),
                ), 52),
                False,
                False,
                0,
            )
            self.listbox.add(row)
            if app.id == selected_id:
                selected_row = row

        self.listbox.show_all()
        if selected_row is not None:
            self.listbox.select_row(selected_row)
        elif self.listbox.get_children() and self.container.get_realized():
            # Keep the detail pane useful on first load while preserving an
            # explicit selection when filters or deep links are active.
            self.listbox.select_row(self.listbox.get_children()[0])
        self.stack.set_visible_child_name("list")

    def _on_sort(self, index: int, descending: bool) -> None:
        if index >= 4:
            return
        self._sort_key = ("name", "source", "scope", "version")[index]
        self._sort_descending = descending
        self.render()

    def _build_app_icon(self, icon_name: str, size: int = 32) -> Gtk.Image:
        theme = Gtk.IconTheme.get_default()
        if icon_name:
            if Path(icon_name).is_file():
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_name, size, size, True)
                    return Gtk.Image.new_from_pixbuf(pb)
                except Exception:
                    pass
            if theme is not None and theme.has_icon(icon_name):
                img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DND)
                img.set_pixel_size(size)
                return img
            # Check Flatpak export icon directories when theme doesn't index them directly.
            for exp_root in (
                Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "icons",
                Path("/var/lib/flatpak/exports/share/icons"),
            ):
                if exp_root.is_dir():
                    for ext in ("svg", "png"):
                        for hit in exp_root.glob(f"hicolor/*/apps/{icon_name}.{ext}"):
                            try:
                                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(hit), size, size, True)
                                return Gtk.Image.new_from_pixbuf(pb)
                            except Exception:
                                pass
        img = Gtk.Image.new_from_icon_name("application-x-executable-symbolic", Gtk.IconSize.DND)
        img.set_pixel_size(size)
        return img

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_app = getattr(row, "_app_item", None) if row is not None else None
        if self.selected_app is None:
            self.detail_card.hide()
            return
        app = self.selected_app
        meta_text = (
            f"{self._tr('Paket', 'Package')}: {app.package_name or app.id}  •  "
            f"{self._tr('Sürüm', 'Version')}: {app.version or '—'}\n"
            f"{self._tr('Masaüstü Dosyası', 'Desktop File')}: {app.desktop_file or '—'}\n"
            f"{self._tr('Kurulum Yolu', 'Install Path')}: {app.install_path or '—'}"
        )
        source = _SOURCE_LABELS.get(app.source, app.source)
        self.detail_title.set_text(self._name(app))
        resolved_img = self._build_app_icon(app.icon, size=48)
        if resolved_img.get_storage_type() == Gtk.ImageType.PIXBUF and resolved_img.get_pixbuf() is not None:
            self.detail_icon.set_from_pixbuf(resolved_img.get_pixbuf())
        else:
            icon_n = resolved_img.get_icon_name()[0] if resolved_img.get_icon_name() else "application-x-executable-symbolic"
            self.detail_icon.set_from_icon_name(icon_n or "application-x-executable-symbolic", Gtk.IconSize.DIALOG)
        scope = self._tr("Kullanıcı", "User") if install_scope(app) == "user" else self._tr("Sistem", "System")
        self.detail_summary.set_text(" · ".join(filter(None, (source, scope, app.version))))
        self.detail_meta.set_text(meta_text)
        find_startup = getattr(self.window, "startup_entry_for_app", None)
        has_startup = find_startup is not None and find_startup(app) is not None
        self.startup_btn.set_visible(has_startup)
        self.startup_btn.get_parent().set_visible(has_startup)
        self.launch_btn.set_sensitive(bool(app.executable))
        # Keep handoff actions available; the shell reports launch failures/status.
        self.sd_details_btn.set_sensitive(True)
        self.sd_remove_btn.set_sensitive(True)
        can_view_permissions = app.source == SOURCE_FLATPAK and hasattr(self.window, "permissions_page")
        self.permissions_btn.set_visible(can_view_permissions)
        self.permissions_btn.get_parent().set_visible(can_view_permissions)
        self.detail_launch_btn.set_sensitive(bool(app.executable))
        self.detail_overflow.set_items(self._app_context_items(app))
        if self._mobile_mode:
            self.detail_card.show()
            self._show_mobile_detail()
        elif self._detail_requested:
            self.detail_card.show()
        else:
            # Wide screens default to a full-width inventory. Details open on
            # activation or through the contextual Details action.
            self.detail_card.hide()

    def _app_context_items(self, app: UnifiedApplication | None) -> list[tuple]:
        if app is None:
            return []
        pkg_id = app.package_name or app.id
        find_startup = getattr(self.window, "startup_entry_for_app", None)
        has_startup = find_startup is not None and find_startup(app) is not None
        can_perms = app.source == SOURCE_FLATPAK and hasattr(self.window, "permissions_page")
        items: list[tuple] = [
            (
                self._tr("Başlat", "Launch"),
                lambda a=app: self._launch_specific_app(a),
                bool(app.executable),
                False,
                "media-playback-start-symbolic",
            ),
            (
                self._tr("SourceDock'ta Aç", "Open in SourceDock"),
                lambda a=app: self._sourcedock_details_for(a),
                True,
                False,
                "system-software-install-symbolic",
            ),
            (
                self._tr("Uygulama Ayrıntıları", "Application Details"),
                lambda a=app: self._open_app_details_dialog(a),
                True,
                False,
                "dialog-information-symbolic",
            ),
        ]
        if can_perms:
            items.append((
                self._tr("Flatpak İzinlerini Yönet", "Manage Flatpak Permissions"),
                lambda a=app: self._open_permissions_for(a),
                True,
                False,
                "security-high-symbolic",
            ))
        if has_startup:
            items.append((
                self._tr("Başlangıç İlişkileri", "Startup Links"),
                lambda a=app: self.window.open_startup_for_app(a),
                True,
                False,
                "system-run-symbolic",
            ))
        items.append((
            self._tr("Uygulama Kimliğini Kopyala", "Copy App ID"),
            lambda pid=pkg_id: copy_to_clipboard(self.listbox, pid),
            bool(pkg_id),
            False,
            "edit-copy-symbolic",
        ))
        items.append(("---", lambda: None, True, False))
        items.append((
            self._tr("Kaldır", "Uninstall"),
            lambda a=app: self._sourcedock_uninstall_for(a),
            True,
            True,
            "user-trash-symbolic",
        ))
        return items

    def _on_row_activated(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        app = getattr(row, "_app_item", None)
        if app is not None:
            self._detail_requested = True
            self._on_row_selected(_lb, row)

    def _launch_specific_app(self, app: UnifiedApplication) -> None:
        if app.executable:
            subprocess.Popen(
                [app.executable],
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _sourcedock_details_for(self, app: UnifiedApplication) -> None:
        self.window.request_sourcedock("details", desktop_id_for_app(app))

    def _sourcedock_uninstall_for(self, app: UnifiedApplication) -> None:
        self.window.request_sourcedock("uninstall", desktop_id_for_app(app))

    def _open_permissions_for(self, app: UnifiedApplication) -> None:
        app_id = app.package_name or app.id.removeprefix(f"{SOURCE_FLATPAK}:")
        self.window.permissions_page.open_app(app_id)
        self.window._navigate_to("permissions")

    def _open_app_details_dialog(self, app: UnifiedApplication) -> None:
        dlg = Gtk.Dialog(
            title=self._name(app),
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(480, 280)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        source = _SOURCE_LABELS.get(app.source, app.source)
        scope = self._tr("Kullanıcı", "User") if install_scope(app) == "user" else self._tr("Sistem", "System")
        for k, v in (
            (self._tr("Kaynak", "Source"), source),
            (self._tr("Kapsam", "Scope"), scope),
            (self._tr("Paket / Kimlik", "Package / ID"), app.package_name or app.id),
            (self._tr("Sürüm", "Version"), app.version or "—"),
            (self._tr("Masaüstü Dosyası", "Desktop File"), app.desktop_file or "—"),
            (self._tr("Kurulum Yolu", "Install Path"), app.install_path or "—"),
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

    def _on_view_permissions(self, _button: Gtk.Button) -> None:
        app = self.selected_app
        if app is not None and app.source == SOURCE_FLATPAK:
            app_id = app.package_name or app.id.removeprefix(f"{SOURCE_FLATPAK}:")
            self.window.permissions_page.open_app(app_id)
            self.window._navigate_to("permissions")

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
            self.window.request_sourcedock("details", target=desktop_id_for_app(self.selected_app))

    def _on_sourcedock_uninstall(self, _btn: Gtk.Button) -> None:
        if self.selected_app is None:
            return
        self.window.request_sourcedock("uninstall", target=desktop_id_for_app(self.selected_app))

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
