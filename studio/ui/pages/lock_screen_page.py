"""Lock-screen theme and power options page."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from studio.core.history import ActionHistoryStore
from studio.lock_screen.service import LockScreenThemeService, LockScreenThemeStatus
from studio.power.extension_manager import (
    LOCK_POWER_EXT_UUID,
    disable_extension_by_uuid,
    enable_extension_by_uuid,
    get_lock_power_status,
    install_lock_power_extension,
    lock_power_config_path,
    query_lock_power_capabilities,
    read_lock_power_config,
    uninstall_lock_power_extension,
    write_lock_power_config,
)
from studio.ui.components import information_row, section_title, setting_row, settings_group, status_badge
from studio.ui.presentation import StudioPageHeader


class LockScreenPageController:
    """GTK3 controls for independently managed lock-screen settings."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore | None = None) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.theme_service = LockScreenThemeService()
        self.theme_status: LockScreenThemeStatus | None = None
        self._building = False
        self._build_ui()
        self.reload()

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self.window.preferences.language == "tr" else en_text

    def _build_ui(self) -> None:
        refresh = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        refresh.get_style_context().add_class("kit-secondary-action")
        refresh.connect("clicked", lambda _button: self.reload())
        self.container.pack_start(StudioPageHeader(
            self._tr("Kilit Ekranı", "Lock Screen"),
            self._tr("Kilit ekranı temasını ve güvenli güç seçeneklerini yönetin.", "Manage the lock-screen theme and safe power options."),
            actions=(refresh,),
        ), False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.container.pack_start(self.status, False, False, 0)
        self.theme_group = settings_group()
        self.container.pack_start(section_title(self._tr("Kilit ekranı teması", "Lock-screen theme")), False, False, 0)
        self.container.pack_start(self.theme_group, False, False, 0)
        self.theme_combo = Gtk.ComboBoxText()
        for key, tr, en in (("default", "Sistem varsayılanı", "System default"), ("desktop", "Masaüstü temasını kullan", "Use desktop theme"), ("light", "Açık tema", "Light theme"), ("dark", "Koyu tema", "Dark theme")):
            self.theme_combo.append(key, self._tr(tr, en))
        self.theme_combo.connect("changed", self._theme_changed)
        self.theme_group.pack_start(setting_row(self._tr("Tema", "Theme"), self.theme_combo, self._tr("Kaynaklar sistemden dinamik olarak algılanır.", "Resources are discovered dynamically from the system.")), False, False, 0)
        restore = Gtk.Button(label=self._tr("Varsayılana dön", "Restore default"))
        restore.connect("clicked", self._restore_theme)
        self.theme_group.pack_start(setting_row(self._tr("Yapılandırma yedeği", "Configuration backup"), restore, self._tr("Orijinal JSON dosyası korunur ve gerektiğinde geri yüklenir.", "The original JSON is preserved and can be restored.")), False, False, 0)

        self.power_group = settings_group()
        self.container.pack_start(section_title(self._tr("Kilit ekranı güç seçenekleri", "Lock-screen power options")), False, False, 0)
        self.container.pack_start(self.power_group, False, False, 0)
        self.enabled = Gtk.Switch()
        self.enabled.connect("state-set", self._power_changed)
        self.power_group.pack_start(setting_row(self._tr("Kilit ekranında ek güç seçeneklerini göster", "Show additional power options on the lock screen"), self.enabled, self._tr("Mevcut Askıya Al seçeneği korunur; bu seçenekler yalnızca sistem izin veriyorsa etkinleşir.", "The existing Suspend action is preserved; these actions are enabled only when allowed by the system.")), False, False, 0)
        self.switches: dict[str, Gtk.Switch] = {}
        for key, tr, en in (("hibernate", "Hazırda Beklet", "Hibernate"), ("reboot", "Yeniden Başlat", "Restart"), ("poweroff", "Gücü Kapat", "Power off")):
            switch = Gtk.Switch()
            switch.connect("state-set", self._option_changed, key)
            self.switches[key] = switch
            self.power_group.pack_start(setting_row(self._tr(tr, en), switch, self._tr("Sistem izin vermiyorsa seçenek pasif kalır.", "The option remains unavailable when the system denies it.")), False, False, 0)
        self.power_note = Gtk.Label(xalign=0, wrap=True)
        self.power_note.get_style_context().add_class("dim-label")
        self.container.pack_start(self.power_note, False, False, 0)

    def reload(self) -> None:
        self._building = True
        self.theme_status = self.theme_service.inspect()
        status = self.theme_status
        if not status.supported:
            self.theme_combo.set_sensitive(False)
            self.status.set_text(self._tr("Bu dağıtım/GNOME modu desteklenmiyor; sistem dosyası değiştirilmedi.", "This distribution/GNOME mode is unsupported; no system file was modified."))
        else:
            self.theme_combo.set_sensitive(True)
            self.theme_combo.set_active_id(status.applied_mode)
            detail = f"{status.distro_name} · GNOME {status.gnome_version or '?'} · {status.mode_path}"
            if status.reverted_by_update:
                detail += self._tr(" · Paket güncellemesi değişikliği geri almış olabilir.", " · A package update may have reverted the change.")
            self.status.set_text(detail)
        config = read_lock_power_config()
        capabilities = query_lock_power_capabilities()
        config["capabilities"] = capabilities
        extension = get_lock_power_status()
        self.enabled.set_active(bool(config.get("enabled", False)) and extension.installed)
        for key, switch in self.switches.items():
            switch.set_active(bool(config.get(key, False)))
            switch.set_sensitive(capabilities.get(key) == "yes")
            if capabilities.get(key) != "yes":
                switch.set_tooltip_text(self._tr("Bu işlem systemd-logind tarafından izinli değil.", "This action is not allowed by systemd-logind."))
        unavailable = [key for key, value in capabilities.items() if value != "yes"]
        note = self._tr("Kilit ekranından güç işlemleri kaydedilmemiş çalışmaları kaybettirebilir. Polkit kuralları gevşetilmez ve inhibitörler zorlanmaz.", "Power actions from the lock screen can lose unsaved work. Polkit rules are not weakened and inhibitors are not bypassed.")
        if unavailable:
            note += " " + self._tr("İzin verilmeyen seçenekler pasif bırakıldı: ", "Unavailable options are disabled: ") + ", ".join(unavailable)
        self.power_note.set_text(note)
        self._building = False

    def _theme_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._building or not combo.get_active_id() or not self.theme_status or not self.theme_status.supported:
            return
        try:
            self.theme_service.apply(combo.get_active_id())
            self.status.set_text(self._tr("Tema uygulandı. Oturumu kapatıp yeniden açmanız gerekebilir.", "Theme applied. You may need to sign out and back in."))
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            self.status.set_text(str(exc))

    def _restore_theme(self, _button: Gtk.Button) -> None:
        try:
            self.theme_service.restore()
            self.reload()
        except (OSError, RuntimeError, ValueError, PermissionError) as exc:
            self.status.set_text(str(exc))

    def _power_changed(self, switch: Gtk.Switch, _state: bool) -> None:
        if self._building:
            return
        self._save_power(enabled=switch.get_active())

    def _option_changed(self, switch: Gtk.Switch, _state: bool, key: str) -> None:
        if self._building:
            return
        self._save_power(**{key: switch.get_active()})

    def _save_power(self, **changes: object) -> None:
        config = read_lock_power_config()
        config.update(changes)
        config.setdefault("enabled", False)
        config["labels"] = {
            "hibernate": self._tr("Hazırda Beklet", "Hibernate"),
            "reboot": self._tr("Yeniden Başlat", "Restart"),
            "poweroff": self._tr("Gücü Kapat", "Power off"),
        }
        for key, switch in self.switches.items():
            config.setdefault(key, switch.get_active())
        if config.get("enabled"):
            installed, message = install_lock_power_extension()
            if not installed:
                self.status.set_text(message)
                return
            enabled, message = enable_extension_by_uuid(LOCK_POWER_EXT_UUID)
            if not enabled:
                self.status.set_text(message)
                return
        else:
            disable_extension_by_uuid(LOCK_POWER_EXT_UUID)
        write_lock_power_config(config)
        self.status.set_text(self._tr("Eklenti ayarı kaydedildi; kilitleyip açarak doğrulayın.", "Extension setting saved; lock and unlock to verify."))
