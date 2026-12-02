"""Advanced Desktop Settings page controller (Section 6)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import threading
from typing import Any
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner, resolve_symbolic_icon

from i18n import translate_desktop_settings_error
from studio.core.history import ActionHistoryStore
from studio.desktop_settings.cursor_diagnostics import collect_cursor_diagnostics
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
    "wm_focus_mode": ("Pencere odaklanma davranışı", "Window focus behavior"),
    "wm_button_layout": ("Başlık çubuğu düğmeleri", "Title bar buttons"),
    "wm_double_click": ("Başlık çubuğuna çift tıklama", "Titlebar Double-Click Action"),
    "mutter_center_new_windows": ("Yeni pencereleri ortala", "Center New Windows"),
    "mutter_attach_modal_dialogs": ("Modal Diyalogları Pencereye Bağla", "Attach Modal Dialogs"),
    "interface_enable_animations": ("Arayüz animasyonları", "Interface animations"),
    "interface_color_scheme": ("Sistem renk teması", "System color theme"),
    "interface_text_scaling": ("Metin ölçeği", "Text Scaling Factor"),
    "interface_font_name": ("Arayüz yazı tipi", "Interface Font"),
    "interface_cursor_size": ("İmleç boyutu", "Cursor Size"),
    "interface_cursor_theme": ("İmleç teması", "Cursor Theme"),
    "mouse_speed": ("Fare hızı", "Mouse Pointer Speed"),
    "mouse_natural_scroll": ("Farede doğal kaydırma", "Mouse Natural Scrolling"),
    "touchpad_tap_to_click": ("Dokunmatik yüzeye dokunarak tıklama", "Touchpad Tap-to-Click"),
    "touchpad_natural_scroll": ("Dokunmatik yüzeyde doğal kaydırma", "Touchpad Natural Scrolling"),
    "touchpad_speed": ("Dokunmatik yüzey hızı", "Touchpad Speed"),
    "keyboard_repeat": ("Tuş tekrarı", "Key Repeat"),
    "keyboard_delay": ("Tuş Tekrar Gecikmesi (ms)", "Key Repeat Delay (ms)"),
    "mutter_dynamic_workspaces": ("Dinamik çalışma alanları", "Dynamic Workspaces"),
    "wm_num_workspaces": ("Sabit çalışma alanı sayısı", "Number of Workspaces"),
    "mutter_workspaces_primary_only": ("Çalışma Alanları Yalnızca Ana Ekranda", "Workspaces on Primary Display Only"),
}


_SETTING_DESCRIPTIONS = {
    "interface_enable_animations": (
        "Pencere ve masaüstü geçişlerinde animasyon kullanır.",
        "Use animations for window and desktop transitions.",
    ),
    "wm_button_layout": (
        "Pencere düğmelerinin yerini seçin.",
        "Choose where the window buttons appear.",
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


def _move_layout_button(layout: str, button: str, side: str) -> str:
    left, _, right = layout.partition(":")
    sides = [[item for item in value.split(",") if item and item != button] for value in (left, right)]
    if side in {"left", "right"}:
        sides[side == "right"].append(button)
    return ":".join(",".join(values) for values in sides)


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
        self._technical: Gtk.Expander | None = None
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

        self.header = StudioPageHeader(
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
        self.content_box.set_hexpand(True)
        self._cols_box: Gtk.Box | None = None
        self.container.connect("size-allocate", self._on_desktop_allocate)
        self.container.pack_start(self.content_box, True, True, 0)

    def _on_desktop_allocate(self, _widget: Gtk.Widget, allocation) -> None:
        if self._cols_box is None or allocation is None or allocation.width <= 0:
            return
        is_wide = allocation.width >= 740
        orientation = Gtk.Orientation.HORIZONTAL if is_wide else Gtk.Orientation.VERTICAL
        if self._cols_box.get_orientation() != orientation:
            self._cols_box.set_orientation(orientation)
            self._cols_box.set_homogeneous(is_wide and len(self._cols_box.get_children()) > 1)
            self._cols_box.set_homogeneous(orientation == Gtk.Orientation.HORIZONTAL)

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
        for desc, value in items:
            if desc.setting_id in self.previous_values and self.previous_values[desc.setting_id] == value:
                del self.previous_values[desc.setting_id]
        self._render()
        return False

    def _render(self, *, preserve_drafts: bool = False) -> None:
        drafts = {key: entry.get_text() for key, entry in self._draft_entries.items()} if preserve_drafts else {}
        self._draft_entries.clear()
        self._undo_buttons.clear()
        expanded = self._technical is not None and self._technical.get_expanded()
        self._technical = None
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

        cols_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        cols_box.set_hexpand(True)
        left_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        left_col.set_hexpand(True)
        right_col.set_hexpand(True)
        left_weight = 0
        right_weight = 0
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
            if cat_key == "appearance":
                diag_btn = Gtk.Button(label=self._tr("Denetle", "Check"))
                diag_btn.connect("clicked", lambda _b: self._open_cursor_diagnostics())
                group.pack_start(
                    setting_row(
                        self._tr("İmleç uyumluluğu", "Cursor compatibility"),
                        diag_btn,
                        self._tr(
                            "GNOME, XWayland ve GTK yapılandırmalarındaki imleç boyutunu denetleyin.",
                            "Inspect cursor size across GNOME, XWayland, and GTK settings.",
                        ),
                    ),
                    False,
                    False,
                    0,
                )
            section.pack_start(group, False, False, 0)
            if left_weight <= right_weight:
                left_col.pack_start(section, False, False, 0)
                left_weight += len(rows) + 1
            else:
                right_col.pack_start(section, False, False, 0)
                right_weight += len(rows) + 1
        cols_box.pack_start(left_col, True, True, 0)
        if right_weight > 0:
            cols_box.pack_start(right_col, True, True, 0)
        width = self.container.get_allocated_width()
        is_wide = width <= 1 or width >= 740
        cols_box.set_orientation(Gtk.Orientation.HORIZONTAL if is_wide else Gtk.Orientation.VERTICAL)
        cols_box.set_homogeneous(is_wide and right_weight > 0)
        self._cols_box = cols_box
        self.content_box.pack_start(cols_box, False, False, 0)

        advanced = self._technical = Gtk.Expander(
            label=self._tr("Teknik değerler ve varsayılanlar", "Technical values and defaults"),
            expanded=expanded,
        )
        technical = settings_group()
        for desc, _value in self.supported:
            title = self._tr(*_SETTING_LABELS.get(desc.setting_id, (desc.key, desc.key)))
            reset = Gtk.Button(label=self._tr("Varsayılanı yükle", "Restore default"))
            reset.connect("clicked", lambda _button, setting=desc: self._reset(setting))
            technical.pack_start(setting_row(title, reset, f"{desc.schema} / {desc.key}"), False, False, 0)
        advanced.add(technical)
        self.content_box.pack_start(advanced, False, False, 0)
        self.content_box.show_all()

    def _build_setting_row(self, desc: DesktopSettingDescriptor, current_val: Any) -> Gtk.Widget:
        title = self._tr(*_SETTING_LABELS.get(desc.setting_id, (desc.key, desc.key)))
        description = self._tr(*_SETTING_DESCRIPTIONS.get(desc.setting_id, ("", "")))
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        if desc.setting_id == "interface_font_name":
            control = Gtk.FontButton(font=str(current_val))
            control.connect("font-set", lambda font: self._apply(desc, font.get_font()))
        elif desc.setting_id == "wm_button_layout":
            control = Gtk.Button(label=self._tr("Düzenle", "Edit layout"))
            control.connect("clicked", lambda _button: self._edit_titlebar_layout(desc))
        elif desc.value_type == "bool":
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
        if isinstance(control, (Gtk.ComboBoxText, Gtk.SpinButton, Gtk.Entry, Gtk.FontButton)):
            control.set_size_request(150, -1)
        actions.pack_start(control, False, False, 0)
        undo = self._icon_action("edit-undo-symbolic", self._tr("Geri Al", "Undo"), self._revert, desc)
        undo.set_no_show_all(True)
        undo.set_visible(desc.setting_id in self.previous_values)
        self._undo_buttons[desc.setting_id] = undo
        actions.pack_start(undo, False, False, 0)
        return setting_row(title, actions, description)

    def _open_cursor_diagnostics(self) -> None:
        report = collect_cursor_diagnostics()
        dlg = Gtk.Dialog(
            title=self._tr("İmleç Uyumluluğu Tanılaması", "Cursor Compatibility Diagnostics"),
            transient_for=self.window,
            modal=True,
            destroy_with_parent=True,
        )
        dlg.get_style_context().add_class("kit-window")
        dlg.set_default_size(520, 360)
        box = dlg.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)

        rows = [
            (self._tr("Oturum Türü", "Session Type"), report.session_type),
            (self._tr("GSettings İmleç Teması", "GSettings Cursor Theme"), report.gsettings_theme or "—"),
            (self._tr("GSettings İmleç Boyutu", "GSettings Cursor Size"), f"{report.gsettings_size} px"),
            (self._tr("Metin Ölçeği", "Text Scaling Factor"), f"{report.text_scaling_factor:.2f}"),
            ("XWayland xrdb", ", ".join(f"{k}={v}" for k, v in report.xcursor_xrdb.items()) or self._tr("Tanımlı değil", "Not set")),
            (
                self._tr("Ortam Değişkenleri", "Environment Variables"),
                ", ".join(f"{k}={v}" for k, v in report.env_vars.items()) or self._tr("Özel geçersiz kılma yok", "No overrides"),
            ),
        ]
        group = settings_group()
        for k, v in rows:
            group.pack_start(setting_row(k, Gtk.Label(label=v, xalign=1, selectable=True)), False, False, 0)
        box.pack_start(group, False, False, 0)

        if report.conflicts:
            box.pack_start(
                inline_banner(
                    self._tr("Çakışan imleç ayarları tespit edildi:\n", "Conflicting cursor settings detected:\n")
                    + "\n".join(report.conflicts),
                    role="warning",
                    language=self._lang(),
                ),
                False,
                False,
                0,
            )
        else:
            box.pack_start(
                inline_banner(
                    self._tr(
                        "GNOME, XWayland ve GTK imleç boyutları tutarlı görünüyor. Wayland ve XWayland/Qt/Electron uygulamaları mantıksal ve fiziksel piksel ölçeklendirmesini farklı yorumlayabilir; değişiklikler için uygulamayı yeniden başlatmanız gerekebilir.",
                        "GNOME, XWayland, and GTK cursor sizes are consistent. Wayland and XWayland/Qt/Electron apps may interpret logical vs physical scaling differently; an app restart may be required.",
                    ),
                    role="info",
                    language=self._lang(),
                ),
                False,
                False,
                0,
            )
        dlg.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dlg.show_all()
        dlg.run()
        dlg.destroy()

    def _edit_titlebar_layout(self, desc: DesktopSettingDescriptor) -> None:
        current = next((str(value) for setting, value in self.supported if setting == desc), ":")
        dialog = Gtk.Dialog(
            title=self._tr("Başlık çubuğu düğmeleri", "Title bar buttons"),
            transient_for=self.window, modal=True, destroy_with_parent=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        apply = dialog.add_button(self._tr("Uygula", "Apply"), Gtk.ResponseType.APPLY)
        apply.get_style_context().add_class("suggested-action")
        form = dialog.get_content_area()
        form.set_spacing(8)
        form.set_border_width(12)
        group = settings_group()
        form.pack_start(group, False, False, 0)

        raw = Gtk.Entry(text=current, width_chars=26)
        raw.get_accessible().set_name(self._tr("Ham yerleşim değeri", "Raw layout value"))
        left, _, right = current.partition(":")
        for token, labels in (
            ("close", ("Kapat", "Close")), ("minimize", ("Küçült", "Minimize")),
            ("maximize", ("Büyüt", "Maximize")), ("appmenu", ("Uygulama menüsü", "Application menu")),
        ):
            combo = Gtk.ComboBoxText()
            for key, position in (("left", ("Sol", "Left")), ("right", ("Sağ", "Right")),
                                  ("hidden", ("Gizli", "Hidden"))):
                combo.append(key, self._tr(*position))
            combo.set_active_id("left" if token in left.split(",") else "right" if token in right.split(",") else "hidden")
            combo.connect("changed", lambda widget, button=token: raw.set_text(
                _move_layout_button(raw.get_text(), button, widget.get_active_id() or "hidden"),
            ))
            group.pack_start(setting_row(self._tr(*labels), combo), False, False, 0)

        technical = Gtk.Expander(label=self._tr("Ham yerleşim değeri", "Raw layout value"))
        technical.add(raw)
        form.pack_start(technical, False, False, 0)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.APPLY and raw.get_text() != current:
            self._apply(desc, raw.get_text())
        dialog.destroy()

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
                previous = self.previous_values.get(desc.setting_id, result.previous_value)
                if previous == result.verified_value:
                    self.previous_values.pop(desc.setting_id, None)
                else:
                    self.previous_values[desc.setting_id] = previous
                undo = self._undo_buttons.get(desc.setting_id)
                if undo is not None:
                    undo.set_visible(desc.setting_id in self.previous_values)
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
        previous = next((value for setting, value in self.supported if setting == desc), None)
        ok = self.service.adapter.reset_key(desc.schema, desc.key)
        if ok:
            self.previous_values.setdefault(desc.setting_id, previous)
            self._show_banner(self._tr("Varsayılan değer yüklendi.", "Default restored."))
        else:
            self._show_banner(self._tr("Varsayılan değer yüklenemedi.", "Could not restore the default."), "error")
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
