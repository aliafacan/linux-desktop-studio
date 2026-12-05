"""Redesigned Desktop Layouts page with compact list and real coordinate preview (Faz 6.4)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango

from zorin_ui.gtk3 import empty_state

from i18n import t
from layout_store import LayoutRecord
from studio.ui.components import section_title, status_badge
from studio.ui.theme_bridge import resolve_theme_mode


def parse_layout_coordinates(layout: dict[str, str]) -> list[tuple[str, float, float]]:
    """Parse real 'x,y' coordinates from a LayoutRecord.layout dictionary."""
    points: list[tuple[str, float, float]] = []
    for name, raw in layout.items():
        if not isinstance(raw, str) or "," not in raw:
            continue
        parts = raw.split(",", 1)
        try:
            x = float(parts[0].strip())
            y = float(parts[1].strip())
            points.append((name, x, y))
        except ValueError:
            continue
    return points


class LayoutsPageController:
    """Modern list + real coordinate preview controller for Desktop Layouts."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.records: list[LayoutRecord] = []
        self.selected_record: LayoutRecord | None = None
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        self.save_btn = Gtk.Button(label=t(self._lang(), "layouts_save"))
        self.save_btn.get_style_context().add_class("suggested-action")
        self.save_btn.connect("clicked", self.window.on_save_layout)
        actions.pack_start(self.save_btn, False, False, 0)

        self.reload_btn = Gtk.Button(label=t(self._lang(), "menu_refresh_layouts"))
        self.reload_btn.get_style_context().add_class("kit-secondary-action")
        self.reload_btn.connect("clicked", lambda _b: self.reload(preserve_selection=True))
        actions.pack_start(self.reload_btn, False, False, 0)

        self.header = StudioPageHeader(
            t(self._lang(), "layouts_title"),
            t(self._lang(), "layouts_subtitle"),
            actions=actions,
        )
        self.header.set_stack_actions_on_narrow()
        self.container.pack_start(self.header, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_vexpand(True)
        self.container.pack_start(self.stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(200)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller.add(self.listbox)
        self.stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self.empty_holder, "empty")

        # Real coordinate preview card (shown only when a layout is selected)
        self.preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.preview_card.get_style_context().add_class("ds-surface")
        self.preview_card.set_no_show_all(True)
        self.preview_card.set_visible(False)

        self.preview_title = section_title("")
        self.preview_card.pack_start(self.preview_title, False, False, 0)

        self.preview_meta = Gtk.Label(xalign=0)
        self.preview_meta.get_style_context().add_class("dim-label")
        self.preview_card.pack_start(self.preview_meta, False, False, 0)

        self.preview_area = Gtk.DrawingArea()
        self.preview_area.set_hexpand(True)
        self.preview_area.set_size_request(-1, 130)
        self.preview_area.connect("draw", self._on_draw_preview)
        self.preview_card.pack_start(self.preview_area, False, False, 0)
        self.container.pack_start(self.preview_card, False, False, 0)

        # Startup & Auto-Protection summary card (read-only reflection of real backend state)
        self.startup_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.startup_card.get_style_context().add_class("ds-surface")
        self.startup_card.set_margin_top(4)
        self.startup_card_title = section_title(
            self._tr("Başlangıç ve Otomatik Koruma", "Startup & Auto-Protection")
        )
        self.startup_card.pack_start(self.startup_card_title, False, False, 0)

        self.startup_info_grid = Gtk.Grid(column_spacing=16, row_spacing=4)
        self.startup_card.pack_start(self.startup_info_grid, False, False, 0)
        self.container.pack_start(self.startup_card, False, False, 0)

        # Compact status footer
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.window.layouts_startup_label = Gtk.Label(xalign=0)
        self.window.layouts_startup_label.get_style_context().add_class("dim-label")
        self.window.layouts_desktop_count_label = Gtk.Label(xalign=1)
        self.window.layouts_desktop_count_label.get_style_context().add_class("dim-label")
        footer.pack_start(self.window.layouts_startup_label, True, True, 0)
        footer.pack_end(self.window.layouts_desktop_count_label, False, False, 0)
        self.container.pack_start(footer, False, False, 0)

        self.window.layouts_status = Gtk.Label(xalign=0)
        self.window.layouts_status.set_line_wrap(True)
        self.container.pack_start(self.window.layouts_status, False, False, 0)

    def refresh_texts(self) -> None:
        self.header.set_texts(t(self._lang(), "layouts_title"), t(self._lang(), "layouts_subtitle"))
        self.save_btn.set_label(t(self._lang(), "layouts_save"))
        self.reload_btn.set_label(t(self._lang(), "menu_refresh_layouts"))
        self.reload(preserve_selection=True)

    def reload(self, preserve_selection: bool = False) -> None:
        selected_key = self.window.selected_layout_key if preserve_selection else None
        self.records = self.window.layout_store.load_all()
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)

        self.window.layouts_desktop_count_label.set_text(
            t(self._lang(), "layouts_desktop_summary").format(count=self.window.desktop_item_count)
        )
        self.window.layouts_startup_label.set_text(self.window._startup_summary_text())
        self._render_startup_card()

        if not self.records:
            for child in list(self.empty_holder.get_children()):
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Kayıtlı masaüstü düzeni yok", "No saved desktop layouts"),
                    self._tr(
                        "Mevcut masaüstü ikon konumlarını kaydetmek için 'Mevcut Düzeni Kaydet' düğmesini kullanın.",
                        "Use 'Save Current Layout' to snapshot current desktop icon positions.",
                    ),
                    icon_name="view-paged-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.stack.set_visible_child_name("empty")
            self.selected_record = None
            self.window.selected_layout_key = None
            self.preview_card.set_visible(False)
            return

        target_row: Gtk.ListBoxRow | None = None
        startup_key = self.window.preferences.startup_layout_key
        narrow = self._is_narrow_window()
        for record in self.records:
            row = Gtk.ListBoxRow()
            row._layout_record = record  # type: ignore[attr-defined]
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            outer.set_margin_top(8)
            outer.set_margin_bottom(8)
            outer.set_margin_start(10)
            outer.set_margin_end(10)

            top_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            icon = Gtk.Image.new_from_icon_name("view-paged-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
            top_line.pack_start(icon, False, False, 0)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            name_lbl = Gtk.Label(label=record.name, xalign=0)
            name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl = Gtk.Label(
                label=f"{record.saved_at} • {record.item_count} {self._tr('öğe', 'items')}",
                xalign=0,
            )
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("dim-label")
            col.pack_start(name_lbl, False, False, 0)
            col.pack_start(sub_lbl, False, False, 0)

            if startup_key == record.key:
                badge = status_badge(self._tr("Başlangıç Düzeni", "Startup Layout"), role="success")
                badge.set_halign(Gtk.Align.START)
                col.pack_start(badge, False, False, 0)

            top_line.pack_start(col, True, True, 0)

            actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            restore_btn = Gtk.Button(label=self._tr("Geri Yükle", "Restore"))
            restore_btn.connect("clicked", self._on_row_restore, record)
            menu_btn = Gtk.Button()
            menu_btn.set_relief(Gtk.ReliefStyle.NONE)
            menu_btn.get_style_context().add_class("icon-button")
            menu_btn.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.MENU))
            menu_btn.connect("clicked", self._on_row_menu, record)
            actions_box.pack_start(restore_btn, False, False, 0)
            actions_box.pack_start(menu_btn, False, False, 0)

            outer.pack_start(top_line, False, False, 0)
            if narrow:
                actions_box.set_halign(Gtk.Align.END)
                outer.pack_start(actions_box, False, False, 0)
            else:
                top_line.pack_end(actions_box, False, False, 0)

            row.add(outer)
            self.listbox.add(row)
            if selected_key and record.key == selected_key:
                target_row = row

        self.listbox.show_all()
        self.stack.set_visible_child_name("list")
        if target_row is None and self.records:
            target_row = self.listbox.get_children()[0]
        if target_row is not None:
            self.listbox.select_row(target_row)

    def _is_narrow_window(self) -> bool:
        get_size = getattr(self.window, "get_size", None)
        if callable(get_size):
            try:
                return int(get_size()[0]) < 1000
            except Exception:
                return False
        return False

    def _render_startup_card(self) -> None:
        self.startup_card_title.set_text(
            self._tr("Başlangıç ve Otomatik Koruma", "Startup & Auto-Protection")
        )
        for child in list(self.startup_info_grid.get_children()):
            self.startup_info_grid.remove(child)

        startup_key = getattr(self.window.preferences, "startup_layout_key", None)
        startup_rec = next((r for r in self.records if r.key == startup_key), None)
        startup_name = startup_rec.name if startup_rec is not None else self._tr("Seçilmedi", "Not set")

        autostart_mgr = getattr(self.window, "autostart", None)
        watcher_mgr = getattr(self.window, "watcher_autostart", None)
        auto_on = bool(autostart_mgr and autostart_mgr.is_enabled())
        watch_on = bool(watcher_mgr and watcher_mgr.is_enabled())

        rows = (
            (
                self._tr("Başlangıç Düzeni:", "Startup Layout:"),
                status_badge(startup_name, role="info" if startup_rec else "neutral"),
            ),
            (
                self._tr("Oturum Açılışında Geri Yükleme:", "Restore on Login:"),
                status_badge(
                    self._tr("Etkin", "Enabled") if auto_on else self._tr("Devre Dışı", "Disabled"),
                    role="success" if auto_on else "neutral",
                ),
            ),
            (
                self._tr("Otomatik Düzen Koruması (İzleyici):", "Auto Layout Guard (Watcher):"),
                status_badge(
                    self._tr("Etkin", "Enabled") if watch_on else self._tr("Devre Dışı", "Disabled"),
                    role="success" if watch_on else "neutral",
                ),
            ),
        )
        for idx, (lbl_txt, badge) in enumerate(rows):
            kl = Gtk.Label(label=lbl_txt, xalign=0)
            kl.get_style_context().add_class("dim-label")
            self.startup_info_grid.attach(kl, 0, idx, 1, 1)
            self.startup_info_grid.attach(badge, 1, idx, 1, 1)
        self.startup_info_grid.show_all()

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        record: LayoutRecord | None = getattr(row, "_layout_record", None) if row is not None else None
        self.selected_record = record
        self.window.selected_layout_key = record.key if record is not None else None
        if record is None:
            self.preview_card.set_visible(False)
            return

        points = parse_layout_coordinates(record.layout)
        self.preview_title.set_text(f"{record.name} — {self._tr('Koordinat Önizlemesi', 'Coordinate Preview')}")
        self.preview_meta.set_text(
            f"{record.saved_at} • {len(points)} / {record.item_count} {self._tr('konumlu öğe', 'positioned items')}"
        )
        self.preview_area.set_visible(bool(points))
        self.preview_card.set_no_show_all(False)
        self.preview_card.show_all()
        self.preview_area.set_visible(bool(points))
        self.preview_area.queue_draw()

    def _on_row_restore(self, btn: Gtk.Button, record: LayoutRecord) -> None:
        self.window.selected_layout_key = record.key
        self.window.on_restore_layout(btn)

    def _on_row_menu(self, btn: Gtk.Button, record: LayoutRecord) -> None:
        self.window.selected_layout_key = record.key
        is_startup = self.window.preferences.startup_layout_key == record.key
        menu = Gtk.Menu()
        mi_auto = Gtk.MenuItem(
            label=self._tr("Başlangıç Düzeninden Kaldır", "Unset Startup Layout")
            if is_startup
            else self._tr("Başlangıç Düzeni Olarak Belirle", "Set as Startup Layout")
        )
        mi_auto.connect("activate", lambda _m: self.window.on_toggle_autoload_layout(btn))
        mi_ren = Gtk.MenuItem(label=t(self._lang(), "layouts_rename"))
        mi_ren.connect("activate", lambda _m: self.window.on_rename_layout(btn))
        mi_del = Gtk.MenuItem(label=t(self._lang(), "layouts_delete"))
        mi_del.connect("activate", lambda _m: self.window.on_delete_layout(btn))
        menu.append(mi_auto)
        menu.append(mi_ren)
        menu.append(mi_del)
        menu.show_all()
        menu.popup_at_widget(btn, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)

    def _on_draw_preview(self, widget: Gtk.DrawingArea, cr) -> bool:
        record = self.selected_record
        if record is None:
            return False
        points = parse_layout_coordinates(record.layout)
        if not points:
            return False

        alloc = widget.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        is_dark = resolve_theme_mode(getattr(self.window.preferences, "theme", "system")) == "dark"
        if is_dark:
            cr.set_source_rgb(0.14, 0.16, 0.18)
        else:
            cr.set_source_rgb(0.94, 0.96, 0.98)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        xs = [p[1] for p in points]
        ys = [p[2] for p in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)
        pad = 18.0
        usable_w = max(20.0, w - 2 * pad - 14.0)
        usable_h = max(20.0, h - 2 * pad - 14.0)

        for _name, px, py in points:
            nx = pad + ((px - min_x) / span_x) * usable_w if max_x > min_x else pad + usable_w * 0.25
            ny = pad + ((py - min_y) / span_y) * usable_h if max_y > min_y else pad + usable_h * 0.25
            cr.set_source_rgba(0.21, 0.52, 0.89, 0.9)
            cr.rectangle(nx, ny, 14, 14)
            cr.fill()
        return False
