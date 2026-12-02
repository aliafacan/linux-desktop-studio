"""Redesigned Icon Settings page with grouped sliders, numeric inputs, and passive preview (Faz 6.4)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

from i18n import t
from studio.ui.components import section_title, settings_group


class IconSettingsPageController:
    """Builds the grouped Icon Settings UI and passive desktop grid preview."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._syncing_spin = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _relayout_icon_grid(self, width: int) -> None:
        cols = 2 if (width >= 700 or width <= 1) else 1
        if cols == self._layout_cols:
            return
        self._layout_cols = cols
        for child in list(self.layout_box.get_children()):
            self.layout_box.remove(child)
        if cols == 2:
            self.layout_box.attach(self.preview_card, 0, 0, 5, 1)
            self.layout_box.attach(self.settings_card, 5, 0, 7, 1)
        else:
            self.layout_box.attach(self.preview_card, 0, 0, 12, 1)
            self.layout_box.attach(self.settings_card, 0, 1, 12, 1)
        self.layout_box.show_all()

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        self.header = StudioPageHeader(
            t(self._lang(), "nav_icon_settings"),
            t(self._lang(), "subtitle"),
        )
        self.window.icon_page_header = self.header
        self.container.pack_start(self.header, False, False, 0)

        # Keep legacy label attributes harmlessly for _refresh_texts compatibility
        self.window.title_label = Gtk.Label()
        self.window.subtitle_label = Gtk.Label()
        self.window.settings_hint_label = Gtk.Label()

        self.controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.controls_box.set_margin_top(4)
        self.window.icon_controls_box = self.controls_box

        self.layout_box = Gtk.Grid(column_spacing=16, row_spacing=16)
        self.layout_box.set_column_homogeneous(True)
        self.layout_box.set_hexpand(True)
        self._layout_cols = 0
        self.controls_box.pack_start(self.layout_box, True, True, 0)

        # Grid Visual Preview Card
        self.preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.preview_card.get_style_context().add_class("ds-surface")
        self.preview_title = section_title(
            self._tr("Masaüstü Yerleşim Önizlemesi", "Desktop Grid Preview")
        )
        self.preview_card.pack_start(self.preview_title, False, False, 0)

        self.preview_area = Gtk.DrawingArea()
        self.preview_area.set_size_request(260, 290)
        self.preview_area.connect("draw", self._on_draw_preview)
        self.preview_card.pack_start(self.preview_area, True, True, 0)

        # Grouped Settings Card
        self.settings_card = settings_group()
        self.settings_card.set_spacing(14)
        self.settings_card.get_style_context().add_class("ds-surface")
        self.settings_group_title = section_title(
            self._tr("Boyut ve Aralık Ayarları", "Size & Spacing")
        )
        self.settings_card.pack_start(self.settings_group_title, False, False, 0)

        (
            self.window.size_slider,
            self.window.size_value_label,
            self.size_spin,
        ) = self._build_slider_row(
            self.settings_card,
            "icon_size",
            32,
            96,
            ((36, "tiny"), (48, "small"), (64, "standard"), (96, "large")),
        )
        (
            self.window.width_slider,
            self.window.width_value_label,
            self.width_spin,
        ) = self._build_slider_row(self.settings_card, "horizontal_spacing", 60, 180, ())
        (
            self.window.height_slider,
            self.window.height_value_label,
            self.height_spin,
        ) = self._build_slider_row(self.settings_card, "vertical_spacing", 60, 180, ())

        for slider in (self.window.size_slider, self.window.width_slider, self.window.height_slider):
            slider.connect("value-changed", self._on_any_slider_changed)
            slider.connect("value-changed", self.window.on_slider_changed)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_box.set_halign(Gtk.Align.END)

        self.window.reset_btn = Gtk.Button()
        self.window.reset_btn.get_style_context().add_class("kit-secondary-action")
        self.window.reset_btn.connect("clicked", self.window.on_reset)
        btn_box.pack_start(self.window.reset_btn, False, False, 0)

        self.window.apply_btn = Gtk.Button()
        self.window.apply_btn.get_style_context().add_class("suggested-action")
        self.window.apply_btn.connect("clicked", self.window.on_apply)
        btn_box.pack_start(self.window.apply_btn, False, False, 0)
        self.settings_card.pack_start(btn_box, False, False, 4)

        self.window.status = Gtk.Label(label="", xalign=0)
        self.window.status.set_line_wrap(True)
        self.settings_card.pack_start(self.window.status, False, False, 0)

        self.preview_card.set_hexpand(True)
        self.settings_card.set_hexpand(True)
        self._relayout_icon_grid(1000)
        self.container.connect(
            "size-allocate",
            lambda _w, alloc: self._relayout_icon_grid(alloc.width) if alloc and alloc.width > 0 else None,
        )
        self.container.pack_start(self.controls_box, False, False, 0)

        self.window.icon_backend_banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.container.pack_start(self.window.icon_backend_banner_box, True, True, 0)

        if self.window.backend is None:
            for ctrl in (
                self.window.size_slider,
                self.window.width_slider,
                self.window.height_slider,
                self.size_spin,
                self.width_spin,
                self.height_spin,
                self.window.reset_btn,
                self.window.apply_btn,
            ):
                ctrl.set_sensitive(False)
            self.controls_box.set_no_show_all(True)
            self.controls_box.hide()

    def _build_slider_row(
        self,
        parent: Gtk.Box,
        title_key: str,
        minimum: int,
        maximum: int,
        marks: tuple[tuple[int, str], ...],
    ) -> tuple[Gtk.Scale, Gtk.Label, Gtk.SpinButton]:
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        title_lbl = Gtk.Label(xalign=0)
        header.pack_start(title_lbl, True, True, 0)

        # Dummy label for ui.py _update_value_labels(); SpinButton displays the single numeric value
        value_lbl = Gtk.Label()
        unit_lbl = Gtk.Label(label="px", xalign=0)
        unit_lbl.get_style_context().add_class("dim-label")
        header.pack_end(unit_lbl, False, False, 0)

        adj = Gtk.Adjustment(value=minimum, lower=minimum, upper=maximum, step_increment=1, page_increment=4)
        spin = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        spin.set_numeric(True)
        spin.set_width_chars(4)
        header.pack_end(spin, False, False, 0)

        slider = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        slider.set_digits(0)
        slider.set_draw_value(False)
        slider.set_hexpand(True)
        slider._title_label = title_lbl
        slider._title_key = title_key
        slider._marks = marks

        section.pack_start(header, False, False, 0)
        section.pack_start(slider, False, False, 0)
        parent.pack_start(section, False, False, 0)
        return slider, value_lbl, spin

    def _on_any_slider_changed(self, _slider: Gtk.Scale) -> None:
        self.preview_area.queue_draw()

    def refresh_texts(self) -> None:
        self.preview_title.set_text(
            self._tr("Masaüstü Düzen Önizlemesi (Pasif)", "Desktop Grid Preview (Passive)")
        )
        self.settings_group_title.set_text(self._tr("Boyut ve Aralık Ayarları", "Size & Spacing"))
        self.preview_area.queue_draw()

    def _on_draw_preview(self, widget: Gtk.DrawingArea, cr) -> bool:
        alloc = widget.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        is_dark = self._lang() and getattr(self.window.preferences, "theme", "light") == "dark"

        # Background surface
        if is_dark:
            cr.set_source_rgb(0.14, 0.16, 0.18)
        else:
            cr.set_source_rgb(0.94, 0.96, 0.98)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        icon_sz = int(self.window.size_slider.get_value())
        h_gap = int(self.window.width_slider.get_value())
        v_gap = int(self.window.height_slider.get_value())

        # Scale down proportionally to fit preview canvas cleanly
        scale = 0.48
        box_sz = max(16, int(round(icon_sz * scale)))
        step_x = max(box_sz + 24.0, h_gap * scale * 1.15)
        step_y = max(box_sz + 20.0, v_gap * scale * 0.72)

        samples = (
            ("folder", self._tr("Klasör", "Folder")),
            ("text-x-generic", self._tr("Belge", "Document")),
            ("drive-harddisk", self._tr("Disk", "Drive")),
            ("image-x-generic", self._tr("Görsel", "Image")),
            ("user-trash", self._tr("Çöp", "Trash")),
            ("applications-other", self._tr("Uygulama", "App")),
        )
        cols = 3
        rows = 2
        total_w = (cols - 1) * step_x + box_sz
        total_h = (rows - 1) * step_y + box_sz + 14.0
        start_x = max(16.0, (w - total_w) / 2.0)
        start_y = max(12.0, (h - total_h) / 2.0)
        theme = Gtk.IconTheme.get_default()

        for idx, (icon_name, label_text) in enumerate(samples):
            r = idx // cols
            c = idx % cols
            ix = start_x + c * step_x
            iy = start_y + r * step_y

            drawn = False
            if theme is not None:
                try:
                    pb = theme.load_icon(icon_name, box_sz, Gtk.IconLookupFlags.FORCE_SIZE)
                    if pb is not None:
                        Gdk.cairo_set_source_pixbuf(cr, pb, ix, iy)
                        cr.paint()
                        drawn = True
                except Exception:
                    drawn = False
            if not drawn:
                cr.set_source_rgba(0.21, 0.52, 0.89, 0.88)
                cr.rectangle(ix, iy, box_sz, box_sz)
                cr.fill()

            # Label underneath
            if is_dark:
                cr.set_source_rgba(0.90, 0.92, 0.95, 0.88)
            else:
                cr.set_source_rgba(0.15, 0.18, 0.22, 0.88)
            cr.set_font_size(9.5)
            ext = cr.text_extents(label_text)
            tx = ix + (box_sz - ext.width) / 2.0
            ty = iy + box_sz + 11.0
            cr.move_to(tx, ty)
            cr.show_text(label_text)
        return False
