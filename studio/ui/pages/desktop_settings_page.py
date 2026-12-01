"""Advanced Desktop Settings page controller (Section 6)."""

from __future__ import annotations

import threading
from typing import Any
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner, page_header, resolve_symbolic_icon

from i18n import translate_desktop_settings_error
from studio.core.history import ActionHistoryStore
from studio.desktop_settings.models import DesktopSettingDescriptor
from studio.desktop_settings.service import DesktopSettingsService
from studio.ui.components import section_title, setting_row, settings_group


_CATEGORY_LABELS: tuple[tuple[str, str, str], ...] = (
    ("appearance", "Görünüm", "Appearance"),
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
    "interface_enable_animations": ("Arayüz Animasyonları", "Interface Animations"),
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


_SETTING_DESCRIPTIONS = {
    "interface_enable_animations": (
        "Pencere ve masaüstü geçişlerinde animasyon kullanır.",
        "Use animations for window and desktop transitions.",
    ),
    "wm_button_layout": (
        "Düğme adlarını virgülle, sol ve sağ tarafı iki noktayla ayırın.",
        "Separate button names with commas and the left and right sides with a colon.",
    ),
    "mutter_dynamic_workspaces": (
        "Çalışma alanlarını kullanımınıza göre ekler ve kaldırır.",
        "Add and remove workspaces as needed.",
    ),
}

_CHOICE_LABELS = {
    "click": ("Tıklayınca", "On click"),
    "sloppy": ("Fare pencereye girince", "On pointer entry"),
    "mouse": ("Fareyi izle", "Follow pointer"),
    "toggle-maximize": ("Ekranı kapla / geri yükle", "Maximize / restore"),
    "toggle-shade": ("Başlık çubuğuna küçült", "Roll up / unroll"),
    "minimize": ("Simge durumuna küçült", "Minimize"),
    "none": ("İşlem yapma", "Do nothing"),
    "default": ("Varsayılan", "Default"),
    "prefer-dark": ("Koyu", "Dark"),
    "prefer-light": ("Açık", "Light"),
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
        self._draft_entries: dict[str, Gtk.Entry] = {}
        self._undo_buttons: dict[str, Gtk.Button] = {}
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
            self._tr("Masaüstü Ayarları", "Desktop Settings"),
            self._tr(
                "Görünümü, pencere davranışını ve giriş aygıtlarını yapılandırın.",
                "Configure appearance, window behavior, and input devices.",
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
            self.banner_slot.pack_start(inline_banner(text, role=level, language=self._lang()), False, False, 0)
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
        if self._destroyed:
            return False
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.supported = items
        self._render()
        return False

    def _render(self, *, preserve_drafts: bool = False) -> None:
        drafts = {key: entry.get_text() for key, entry in self._draft_entries.items()} if preserve_drafts else {}
        self._draft_entries.clear()
        self._undo_buttons.clear()
        self._clear_box(self.content_box)
        if not self.supported:
            self.content_box.pack_start(
                empty_state(
                    self._tr("Masaüstü ayarları kullanılamıyor", "Desktop settings are unavailable"),
                    self._tr(
                        "Bu oturumda düzenlenebilecek GNOME masaüstü ayarı bulunamadı.",
                        "This session provides no editable GNOME desktop settings.",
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
            section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            section.pack_start(section_title(self._tr(tr_title, en_title)), False, False, 0)
            group = settings_group()
            for desc, current_val in rows:
                value = drafts.get(desc.setting_id, current_val)
                group.pack_start(self._build_setting_row(desc, value), False, False, 0)
            section.pack_start(group, False, False, 0)
            self.content_box.pack_start(section, False, False, 0)

        self.content_box.show_all()

    def _build_setting_row(self, desc: DesktopSettingDescriptor, current_val: Any) -> Gtk.Widget:
        title = self._tr(*_SETTING_LABELS.get(desc.setting_id, (desc.key, desc.key)))
        description = self._tr(*_SETTING_DESCRIPTIONS.get(desc.setting_id, ("", "")))
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        if desc.value_type == "bool":
            control = Gtk.Switch(active=bool(current_val))
            control.connect("state-set", lambda _switch, state: not self._apply(desc, bool(state)))
        elif desc.value_type == "enum":
            control = Gtk.ComboBoxText()
            for choice in desc.choices:
                control.append(choice, self._tr(*_CHOICE_LABELS.get(choice, (choice, choice))))
            control.set_active_id(str(current_val))
            control.connect("changed", lambda combo: self._apply(desc, combo.get_active_id() or ""))
        elif desc.value_type in ("int", "float"):
            whole_number = desc.value_type == "int"
            step = 1.0 if whole_number else 0.05
            low = float(desc.min_value if desc.min_value is not None else 0)
            high = float(desc.max_value if desc.max_value is not None else 1000)
            adjustment = Gtk.Adjustment(value=float(current_val), lower=low, upper=high, step_increment=step)
            control = Gtk.SpinButton(adjustment=adjustment, climb_rate=step, digits=0 if whole_number else 2)
            control.connect(
                "value-changed",
                lambda spin: self._apply(desc, int(spin.get_value()) if whole_number else round(spin.get_value(), 2)),
            )
        else:
            control = Gtk.Entry(text=str(current_val or ""), width_chars=15)
            control.connect("activate", lambda entry: self._apply(desc, entry.get_text()))
            self._draft_entries[desc.setting_id] = control

        control.get_accessible().set_name(title)
        actions.pack_start(control, False, False, 0)
        undo = self._icon_action("edit-undo-symbolic", self._tr("Geri Al", "Undo"), self._revert, desc)
        undo.set_sensitive(desc.setting_id in self.previous_values)
        self._undo_buttons[desc.setting_id] = undo
        actions.pack_start(undo, False, False, 0)
        reset = self._icon_action(
            "view-refresh-symbolic",
            self._tr("Varsayılanı Geri Yükle", "Restore Default"),
            self._reset,
            desc,
        )
        actions.pack_start(reset, False, False, 0)
        return setting_row(title, actions, description)

    def _icon_action(self, icon: str, label: str, callback, desc: DesktopSettingDescriptor) -> Gtk.Button:
        button = Gtk.Button.new_from_icon_name(resolve_symbolic_icon(icon), Gtk.IconSize.MENU)
        button.get_style_context().add_class("icon-button")
        button.set_tooltip_text(label)
        button.get_accessible().set_name(label)
        button.connect("clicked", lambda _button: callback(desc))
        return button

    def _apply(self, desc: DesktopSettingDescriptor, value: Any, *, remember: bool = True) -> bool:
        result = self.service.apply_setting(desc.setting_id, value)
        self.history_store.record(
            category="desktop_settings",
            action="set",
            target=f"{desc.schema}.{desc.key}",
            status="success" if result.ok else "failed",
            detail=f"{result.previous_value} -> {result.verified_value}" if result.ok else result.error,
        )
        if result.ok:
            if remember:
                self.previous_values.setdefault(desc.setting_id, result.previous_value)
                if desc.setting_id in self._undo_buttons:
                    self._undo_buttons[desc.setting_id].set_sensitive(True)
            self.supported = [
                (setting, result.verified_value if setting.setting_id == desc.setting_id else saved)
                for setting, saved in self.supported
            ]
            title = self._tr(*_SETTING_LABELS.get(desc.setting_id, (desc.key, desc.key)))
            self._show_banner(self._tr(f"{title} güncellendi.", f"{title} updated."))
        else:
            self._show_banner(translate_desktop_settings_error(self._lang(), result.error), "error")
        return result.ok

    def _revert(self, desc: DesktopSettingDescriptor) -> None:
        if desc.setting_id in self.previous_values and self._apply(
            desc, self.previous_values[desc.setting_id], remember=False,
        ):
            del self.previous_values[desc.setting_id]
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
            self._tr("Masaüstü Ayarları", "Desktop Settings"),
            self._tr(
                "Görünümü, pencere davranışını ve giriş aygıtlarını yapılandırın.",
                "Configure appearance, window behavior, and input devices.",
            ),
        )
        if self._has_loaded:
            self._render(preserve_drafts=True)
