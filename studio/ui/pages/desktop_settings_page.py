"""Advanced Desktop Settings page controller (Section 6)."""

from __future__ import annotations

import threading
from typing import Any
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner, page_header

from studio.core.history import ActionHistoryStore
from studio.desktop_settings.models import DesktopSettingDescriptor
from studio.desktop_settings.service import DesktopSettingsService


_CATEGORY_LABELS: tuple[tuple[str, str, str], ...] = (
    ("appearance", "Görünüm ve Animasyonlar", "Appearance & Animations"),
    ("windows", "Pencereler", "Windows"),
    ("input", "Klavye ve Fare", "Keyboard & Mouse"),
    ("workspaces", "Çalışma Alanları", "Workspaces"),
)

_SETTING_LABELS: dict[str, tuple[str, str]] = {
    "wm_focus_mode": ("Pencere Odaklanma Modu", "Window Focus Mode"),
    "wm_button_layout": ("Başlık Çubuğu Düğme Düzeni", "Titlebar Button Layout"),
    "wm_double_click": ("Başlık Çubuğu Çift Tıklama", "Titlebar Double-Click Action"),
    "mutter_center_new_windows": ("Yeni Pencereleri Ortala", "Center New Windows"),
    "mutter_attach_modal_dialogs": ("Modal Diyalogları Pencereye Bağla", "Attach Modal Dialogs"),
    "interface_enable_animations": ("Sistem Animasyonları", "Enable System Animations"),
    "interface_color_scheme": ("Sistem Renk Tercihi (OS)", "System Color Scheme (OS)"),
    "interface_text_scaling": ("Metin Ölçeği", "Text Scaling Factor"),
    "interface_font_name": ("Arayüz Yazı Tipi", "Interface Font"),
    "interface_cursor_size": ("İmleç Boyutu", "Cursor Size"),
    "interface_cursor_theme": ("İmleç Teması", "Cursor Theme"),
    "mouse_speed": ("Fare Hızı", "Mouse Pointer Speed"),
    "mouse_natural_scroll": ("Fare Doğal Kaydırma", "Mouse Natural Scrolling"),
    "touchpad_tap_to_click": ("Touchpad Dokunarak Tıklama", "Touchpad Tap-to-Click"),
    "touchpad_natural_scroll": ("Touchpad Doğal Kaydırma", "Touchpad Natural Scrolling"),
    "touchpad_speed": ("Touchpad Hızı", "Touchpad Speed"),
    "keyboard_repeat": ("Tuş Tekrarı", "Key Repeat"),
    "keyboard_delay": ("Tuş Tekrar Gecikmesi (ms)", "Key Repeat Delay (ms)"),
    "mutter_dynamic_workspaces": ("Dinamik Çalışma Alanları", "Dynamic Workspaces"),
    "wm_num_workspaces": ("Sabit Çalışma Alanı Sayısı", "Number of Workspaces"),
    "mutter_workspaces_primary_only": ("Çalışma Alanları Yalnızca Ana Ekranda", "Workspaces on Primary Display Only"),
}


class DesktopSettingsPageController:
    """GTK3 controller for capability-gated GSettings Desktop Settings."""

    def __init__(
        self,
        window,
        container: Gtk.Box,
        history_store: ActionHistoryStore,
        service: DesktopSettingsService | None = None,
    ) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.service = service or DesktopSettingsService()
        self.supported: list[tuple[DesktopSettingDescriptor, Any]] = []
        self.previous_values: dict[str, Any] = {}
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
            self._tr("Gelişmiş Masaüstü Ayarları", "Advanced Desktop Settings"),
            self._tr(
                "Yalnızca sisteminizde desteklenen GSettings masaüstü ayarlarını güvenle düzenleyin.",
                "Safely edit only the GSettings desktop options supported by your system.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_slot, False, False, 0)

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.container.pack_start(self.content_box, True, True, 0)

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
            items = self.service.list_supported_settings()
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, items)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, items: list[tuple[DesktopSettingDescriptor, Any]]) -> bool:
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.supported = items
        self._render()
        return False

    def _render(self) -> None:
        self._clear_box(self.content_box)
        if not self.supported:
            self.content_box.pack_start(
                empty_state(
                    self._tr("Desteklenen GSettings Şeması Bulunamadı", "No Supported GSettings Schemas"),
                    self._tr(
                        "Bu ortamda yapılandırılabilir GNOME masaüstü şemaları algılanmadı.",
                        "No configurable GNOME desktop schemas were detected in this environment.",
                    ),
                    icon_name="preferences-desktop-symbolic",
                ),
                False,
                False,
                0,
            )
            self.content_box.show_all()
            return

        by_cat: dict[str, list[tuple[DesktopSettingDescriptor, Any]]] = {}
        for desc, val in self.supported:
            by_cat.setdefault(desc.category, []).append((desc, val))

        for cat_key, tr_title, en_title in _CATEGORY_LABELS:
            rows = by_cat.get(cat_key, [])
            if not rows:
                continue
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class("kit-card")
            title_lbl = Gtk.Label(label=self._tr(tr_title, en_title), xalign=0)
            title_lbl.get_style_context().add_class("kit-card-title")
            card.pack_start(title_lbl, False, False, 0)

            for desc, current_val in rows:
                card.pack_start(self._build_setting_row(desc, current_val), False, False, 0)
            self.content_box.pack_start(card, False, False, 0)

        self.content_box.show_all()

    def _build_setting_row(self, desc: DesktopSettingDescriptor, current_val: Any) -> Gtk.Widget:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tr_lbl, en_lbl = _SETTING_LABELS.get(desc.setting_id, (desc.key, desc.key))
        lbl = Gtk.Label(label=self._tr(tr_lbl, en_lbl), xalign=0)
        lbl_box.pack_start(lbl, False, False, 0)
        sub = Gtk.Label(label=f"{desc.schema} • {desc.key}", xalign=0)
        sub.get_style_context().add_class("kit-caption")
        lbl_box.pack_start(sub, False, False, 0)
        row.pack_start(lbl_box, True, True, 0)

        ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ctrl_box.set_valign(Gtk.Align.CENTER)

        if desc.value_type == "bool":
            sw = Gtk.Switch()
            sw.set_active(bool(current_val))
            sw.connect("state-set", lambda _s, state, d=desc: self._apply(d, bool(state)))
            ctrl_box.pack_start(sw, False, False, 0)
        elif desc.value_type == "enum":
            combo = Gtk.ComboBoxText()
            for choice in desc.choices:
                combo.append(choice, choice)
            combo.set_active_id(str(current_val))
            combo.connect("changed", lambda c, d=desc: self._apply(d, c.get_active_id() or ""))
            ctrl_box.pack_start(combo, False, False, 0)
        elif desc.value_type in ("int", "float"):
            step = 1.0 if desc.value_type == "int" else 0.05
            lo = float(desc.min_value if desc.min_value is not None else 0)
            hi = float(desc.max_value if desc.max_value is not None else 1000)
            adj = Gtk.Adjustment(value=float(current_val), lower=lo, upper=hi, step_increment=step, page_increment=step * 5)
            spin = Gtk.SpinButton(adjustment=adj, climb_rate=step, digits=0 if desc.value_type == "int" else 2)
            spin.connect(
                "value-changed",
                lambda s, d=desc: self._apply(d, int(s.get_value()) if d.value_type == "int" else round(s.get_value(), 2)),
            )
            ctrl_box.pack_start(spin, False, False, 0)
        else:
            entry = Gtk.Entry()
            entry.set_text(str(current_val or ""))
            entry.set_width_chars(20)
            entry.connect("activate", lambda e, d=desc: self._apply(d, e.get_text()))
            ctrl_box.pack_start(entry, False, False, 0)

        if desc.setting_id in self.previous_values:
            undo_btn = Gtk.Button(label=self._tr("Geri Al", "Revert"))
            undo_btn.connect("clicked", lambda _b, d=desc: self._revert(d))
            ctrl_box.pack_start(undo_btn, False, False, 0)

        reset_btn = Gtk.Button(label=self._tr("Varsayılan", "Default"))
        reset_btn.connect("clicked", lambda _b, d=desc: self._reset(d))
        ctrl_box.pack_start(reset_btn, False, False, 0)

        row.pack_end(ctrl_box, False, False, 0)
        return row

    def _apply(self, desc: DesktopSettingDescriptor, value: Any) -> bool:
        res = self.service.apply_setting(desc.setting_id, value)
        self.history_store.record(
            category="desktop_settings",
            action="set",
            target=f"{desc.schema}.{desc.key}",
            status="success" if res.ok else "failed",
            detail=f"{res.previous_value} -> {res.verified_value}" if res.ok else res.error,
        )
        if res.ok:
            self.previous_values.setdefault(desc.setting_id, res.previous_value)
            self._show_banner(
                self._tr(f"Güncellendi: {desc.key} = {res.verified_value}", f"Updated: {desc.key} = {res.verified_value}"),
                "info",
            )
        else:
            self._show_banner(res.error, "error")
        return False

    def _revert(self, desc: DesktopSettingDescriptor) -> None:
        if desc.setting_id not in self.previous_values:
            return
        prev = self.previous_values.pop(desc.setting_id)
        self._apply(desc, prev)
        self.reload_async()

    def _reset(self, desc: DesktopSettingDescriptor) -> None:
        ok = self.service.adapter.reset_key(desc.schema, desc.key)
        self.history_store.record(
            category="desktop_settings",
            action="reset",
            target=f"{desc.schema}.{desc.key}",
            status="success" if ok else "failed",
        )
        self.reload_async()

    def refresh_texts(self) -> None:
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.header.set_texts(
            self._tr("Gelişmiş Masaüstü Ayarları", "Advanced Desktop Settings"),
            self._tr(
                "Yalnızca sisteminizde desteklenen GSettings masaüstü ayarlarını güvenle düzenleyin.",
                "Safely edit only the GSettings desktop options supported by your system.",
            ),
        )
        if self._has_loaded:
            self._render()
