"""Redesigned Icon Settings page with grouped sliders, numeric inputs, and passive preview (Faz 6.4)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from zorin_ui.gtk3 import page_header

from i18n import t


class IconSettingsPageController:
    """Builds the grouped Icon Settings UI and passive desktop grid preview."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._syncing_spin = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        self.header = page_header(
            t(self._lang(), "nav_icon_settings"),
            t(self._lang(), "subtitle"),
        )
        self.window.icon_page_header = self.header
        self.container.pack_start(self.header, False, False, 0)

        # Keep legacy label attributes harmlessly for _refresh_texts compatibility
        self.window.title_label = Gtk.Label()
        self.window.subtitle_label = Gtk.Label()
        self.window.settings_hint_label = Gtk.Label()

        self.controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.window.icon_controls_box = self.controls_box

        # Passive Visual Preview Card
        self.preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.preview_card.get_style_context().add_class("kit-card")
        self.preview_title = Gtk.Label(
            label=self._tr("Masaüstü Düzen Önizlemesi (Pasif)", "Desktop Grid Preview (Passive)"),
            xalign=0,
        )
        self.preview_title.get_style_context().add_class("kit-section-title")
        self.preview_card.pack_start(self.preview_title, False, False, 0)

        self.preview_area = Gtk.DrawingArea()
        self.preview_area.set_size_request(-1, 156)
        self.preview_area.connect("draw", self._on_draw_preview)
        self.preview_card.pack_start(self.preview_area, False, False, 0)
        self.controls_box.pack_start(self.preview_card, False, False, 0)

        # Grouped Settings Card
        self.settings_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.settings_card.get_style_context().add_class("kit-card")
        self.settings_group_title = Gtk.Label(
            label=self._tr("Boyut ve Aralık Ayarları", "Size & Spacing"),
            xalign=0,
        )
        self.settings_group_title.get_style_context().add_class("kit-section-title")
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
        self.window.reset_btn.get_style_context().add_class("destructive-action")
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

        self.controls_box.pack_start(self.settings_card, False, False, 0)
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

        value_lbl = Gtk.Label(xalign=1)
        value_lbl.get_style_context().add_class("dim-label")
        header.pack_end(value_lbl, False, False, 0)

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
        box_sz = max(14.0, icon_sz * scale)
        step_x = max(box_sz + 18.0, h_gap * scale * 1.15)
        step_y = max(box_sz + 16.0, v_gap * scale * 0.72)

        cols = 3
        rows = 2
        total_w = (cols - 1) * step_x + box_sz
        total_h = (rows - 1) * step_y + box_sz + 10.0
        start_x = max(16.0, (w - total_w) / 2.0)
        start_y = max(14.0, (h - total_h) / 2.0)

        for r in range(rows):
            for c in range(cols):
                ix = start_x + c * step_x
                iy = start_y + r * step_y
                # Icon tile
                cr.set_source_rgba(0.21, 0.52, 0.89, 0.88)
                cr.rectangle(ix, iy, box_sz, box_sz)
                cr.fill()
                # Label bar underneath
                if is_dark:
                    cr.set_source_rgba(0.85, 0.88, 0.92, 0.65)
                else:
                    cr.set_source_rgba(0.20, 0.24, 0.28, 0.65)
                cr.rectangle(ix + box_sz * 0.1, iy + box_sz + 4, box_sz * 0.8, 4)
                cr.fill()
        return False
