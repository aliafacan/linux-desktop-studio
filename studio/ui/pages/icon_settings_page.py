"""Redesigned Icon Settings page with grouped sliders, numeric inputs, and passive preview (Faz 6.4)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk

from i18n import t
from studio.desktop_preview import (
    DesktopEnvironmentPreview,
    capture_portal_screenshot,
    collect_desktop_preview_context,
)
from studio.ui.components import section_title, settings_group
from studio.ui.theme_bridge import resolve_theme_mode


class IconSettingsPageController:
    """Builds the grouped Icon Settings UI and passive desktop grid preview."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._syncing_spin = False
        self._preview_mode = "layout"
        self._preview_ctx: DesktopEnvironmentPreview | None = None
        self._wallpaper_pixbuf: GdkPixbuf.Pixbuf | None = None
        self._screenshot_pixbuf: GdkPixbuf.Pixbuf | None = None
        self._build_ui()
        self.refresh_preview_context()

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
            self.layout_box.attach(self.preview_card, 0, 0, 6, 1)
            self.layout_box.attach(self.settings_card, 6, 0, 6, 1)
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
        preview_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.preview_title = section_title(
            self._tr("Masaüstü Yerleşim Önizlemesi", "Desktop Layout Preview")
        )
        preview_head.pack_start(self.preview_title, True, True, 0)
        self.preview_mode_combo = Gtk.ComboBoxText()
        self.preview_mode_combo.append("layout", self._tr("Yerleşim (Temsili)", "Layout (Simulated)"))
        self.preview_mode_combo.append("screenshot", self._tr("Gerçek Ekran Görüntüsü", "Real Screenshot"))
        self.preview_mode_combo.set_active_id("layout")
        self.preview_mode_combo.connect("changed", self._on_preview_mode_changed)
        preview_head.pack_start(self.preview_mode_combo, False, False, 0)
        self.capture_btn = Gtk.Button(label=self._tr("Yakala", "Capture"))
        self.capture_btn.connect("clicked", lambda _b: self._request_real_screenshot())
        preview_head.pack_start(self.capture_btn, False, False, 0)
        self.preview_card.pack_start(preview_head, False, False, 0)

        self.preview_area = Gtk.DrawingArea()
        self.preview_area.set_size_request(300, 320)
        self.preview_area.connect("draw", self._on_draw_preview)
        self.preview_card.pack_start(self.preview_area, True, True, 0)

        self.preview_caption = Gtk.Label(xalign=0, wrap=True)
        self.preview_caption.get_style_context().add_class("ds-secondary-text")
        self.preview_card.pack_start(self.preview_caption, False, False, 0)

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

    def refresh_preview_context(self) -> None:
        try:
            ctx = collect_desktop_preview_context()
        except Exception:
            ctx = None
        self._preview_ctx = ctx
        self._wallpaper_pixbuf = None
        if ctx is not None and ctx.wallpaper_path:
            try:
                self._wallpaper_pixbuf = GdkPixbuf.Pixbuf.new_from_file(ctx.wallpaper_path)
            except Exception:
                self._wallpaper_pixbuf = None
        if hasattr(self, "capture_btn") and ctx is not None:
            self.capture_btn.set_sensitive(ctx.screenshot_portal_available)
            if not ctx.screenshot_portal_available:
                self.capture_btn.set_tooltip_text(
                    self._tr(
                        "Bu oturumda XDG Screenshot Portal kullanılamıyor.",
                        "XDG Screenshot Portal is unavailable in this session.",
                    )
                )
        self._sync_preview_caption()
        if hasattr(self, "preview_area"):
            self.preview_area.queue_draw()

    def _sync_preview_caption(self) -> None:
        if not hasattr(self, "preview_caption"):
            return
        if self._preview_mode == "screenshot" and self._screenshot_pixbuf is not None:
            self.preview_caption.set_text(
                self._tr(
                    "XDG Portal üzerinden alınan gerçek masaüstü görüntüsü gösteriliyor.",
                    "Showing real desktop screenshot captured via XDG Portal.",
                )
            )
            return
        ctx = self._preview_ctx
        mon_text = ""
        if ctx and ctx.monitors:
            m = ctx.monitors[0]
            mon_text = f" ({m['width']}×{m['height']})"
        count = len(ctx.desktop_items) if ctx else 0
        if count > 0:
            self.preview_caption.set_text(
                self._tr(
                    f"Temsili yerleşim önizlemesi{mon_text}: duvar kâğıdı ve Masaüstü klasöründeki {count} öğe ile ölçeklenir.",
                    f"Simulated layout preview{mon_text}: scaled with your wallpaper and {count} Desktop items.",
                )
            )
        else:
            self.preview_caption.set_text(
                self._tr(
                    f"Temsili yerleşim önizlemesi{mon_text}: Masaüstü klasöründe öğe bulunamadı, örnek simgeler gösteriliyor.",
                    f"Simulated layout preview{mon_text}: no Desktop items found, showing sample icons.",
                )
            )

    def _on_preview_mode_changed(self, combo: Gtk.ComboBoxText) -> None:
        mode = combo.get_active_id() or "layout"
        self._preview_mode = mode
        if mode == "screenshot" and self._screenshot_pixbuf is None:
            self._request_real_screenshot()
        else:
            self._sync_preview_caption()
            self.preview_area.queue_draw()

    def _request_real_screenshot(self) -> None:
        if self._preview_ctx is not None and not self._preview_ctx.screenshot_portal_available:
            self._preview_mode = "layout"
            self.preview_mode_combo.set_active_id("layout")
            self._sync_preview_caption()
            return
        self.capture_btn.set_sensitive(False)

        def on_done(ok: bool, path_or_err: str) -> None:
            def finish() -> bool:
                self.capture_btn.set_sensitive(True)
                if ok:
                    try:
                        self._screenshot_pixbuf = GdkPixbuf.Pixbuf.new_from_file(path_or_err)
                        self._preview_mode = "screenshot"
                        self.preview_mode_combo.set_active_id("screenshot")
                    except Exception:
                        self._screenshot_pixbuf = None
                else:
                    self._preview_mode = "layout"
                    self.preview_mode_combo.set_active_id("layout")
                self._sync_preview_caption()
                self.preview_area.queue_draw()
                return False

            from gi.repository import GLib
            GLib.idle_add(finish)

        capture_portal_screenshot(on_done, interactive=False)

    def _on_draw_preview(self, widget: Gtk.DrawingArea, cr) -> bool:
        alloc = widget.get_allocation()
        w, h = max(1, alloc.width), max(1, alloc.height)
        is_dark = resolve_theme_mode(getattr(self.window.preferences, "theme", "system")) == "dark"

        if self._preview_mode == "screenshot" and self._screenshot_pixbuf is not None:
            scaled = self._screenshot_pixbuf.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
            if scaled is not None:
                Gdk.cairo_set_source_pixbuf(cr, scaled, 0, 0)
                cr.paint()
                return False

        # Background wallpaper or fallback surface
        if self._wallpaper_pixbuf is not None:
            scaled_wp = self._wallpaper_pixbuf.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
            if scaled_wp is not None:
                Gdk.cairo_set_source_pixbuf(cr, scaled_wp, 0, 0)
                cr.paint()
                cr.set_source_rgba(0.06, 0.08, 0.12, 0.34 if is_dark else 0.22)
                cr.rectangle(0, 0, w, h)
                cr.fill()
        else:
            if is_dark:
                cr.set_source_rgb(0.14, 0.16, 0.18)
            else:
                cr.set_source_rgb(0.90, 0.93, 0.97)
            cr.rectangle(0, 0, w, h)
            cr.fill()

        icon_sz = int(self.window.size_slider.get_value())
        h_gap = int(self.window.width_slider.get_value())
        v_gap = int(self.window.height_slider.get_value())

        scale = 0.48
        box_sz = max(16, int(round(icon_sz * scale)))
        step_x = max(box_sz + 24.0, h_gap * scale * 1.15)
        step_y = max(box_sz + 20.0, v_gap * scale * 0.72)

        if self._preview_ctx and self._preview_ctx.desktop_items:
            samples = [(item.icon_name, item.name) for item in self._preview_ctx.desktop_items[:12]]
        else:
            samples = [
                ("folder", self._tr("Klasör", "Folder")),
                ("text-x-generic", self._tr("Belge", "Document")),
                ("drive-harddisk", self._tr("Disk", "Drive")),
                ("image-x-generic", self._tr("Görsel", "Image")),
                ("user-trash", self._tr("Çöp", "Trash")),
                ("applications-other", self._tr("Uygulama", "App")),
            ]
        cols = max(1, min(4, int((w - 24) // max(1.0, step_x))))
        start_x = 16.0
        start_y = 16.0
        theme = Gtk.IconTheme.get_default()

        for idx, (icon_name, label_text) in enumerate(samples):
            r = idx // cols
            c = idx % cols
            ix = start_x + c * step_x
            iy = start_y + r * step_y
            if iy + box_sz + 14 > h:
                break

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

            use_light_text = is_dark or self._wallpaper_pixbuf is not None
            if use_light_text:
                cr.set_source_rgba(0.96, 0.97, 0.99, 0.94)
            else:
                cr.set_source_rgba(0.15, 0.18, 0.22, 0.92)
            cr.set_font_size(9.5)
            short_lbl = label_text if len(label_text) <= 12 else (label_text[:11] + "…")
            ext = cr.text_extents(short_lbl)
            tx = ix + (box_sz - ext.width) / 2.0
            ty = iy + box_sz + 11.0
            cr.move_to(tx, ty)
            cr.show_text(short_lbl)
        return False
