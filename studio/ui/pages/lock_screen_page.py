"""Lock-screen theme and power options page."""

from __future__ import annotations

import gi
import threading

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from studio.core.history import ActionHistoryStore
from studio.lock_screen.service import LockScreenThemeService, LockScreenThemeStatus
from studio.power.extension_manager import (
    LOCK_POWER_EXT_UUID,
    disable_extension_by_uuid,
    enable_extension_by_uuid,
    get_lock_power_status,
    install_lock_power_extension,
    query_lock_power_capabilities,
    read_lock_power_config,
    write_lock_power_config,
)
from studio.ui.components import section_title, setting_row, settings_group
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
        self._loaded = False
        self._load_generation = 0
        self._operation_generation = 0
        self._operation_busy = False

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self.window.preferences.language == "tr" else en_text

    def _build_ui(self) -> None:
        refresh = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        refresh.get_style_context().add_class("kit-secondary-action")
        refresh.connect("clicked", lambda _button: self.load_async(force=True))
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
        self._set_theme_options(include_desktop=True)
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

    def reload(self, collected=None) -> None:
        self._building = True
        if collected is None:
            collected = (
                self.theme_service.inspect(),
                read_lock_power_config(),
                query_lock_power_capabilities(),
                get_lock_power_status(),
                None,
            )
        self.theme_status, config, capabilities, extension, desktop_resource = collected
        if desktop_resource is None:
            desktop_resource = self.theme_service._desktop_shell_resource(self.theme_status.themes)
        self._set_theme_options(bool(desktop_resource))
        status = self.theme_status
        if not status.supported or not self.theme_service.can_write(status):
            self.theme_combo.set_sensitive(False)
            message = (
                self._tr("Bu dağıtım/GNOME modu desteklenmiyor; sistem dosyası değiştirilmedi.", "This distribution/GNOME mode is unsupported; no system file was modified.")
                if not status.supported
                else self._tr("Güvenilir kilit ekranı yardımcısı kurulu değil; tema değişikliği salt okunur.", "The trusted lock-screen helper is not installed; theme changes are read-only.")
            )
            self.status.set_text(message)
        else:
            self.theme_combo.set_sensitive(True)
            self.theme_combo.set_active_id(status.applied_mode)
            detail = f"{status.distro_name} · GNOME {status.gnome_version or '?'} · {status.mode_path}"
            if status.reverted_by_update:
                detail += self._tr(" · Paket güncellemesi değişikliği geri almış olabilir.", " · A package update may have reverted the change.")
            self.status.set_text(detail)
        config["capabilities"] = capabilities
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
        self._loaded = True

    def _set_theme_options(self, include_desktop: bool) -> None:
        selected = self.theme_combo.get_active_id() if hasattr(self, "theme_combo") else None
        self.theme_combo.remove_all()
        for key, tr, en in (("default", "Sistem varsayılanı", "System default"),):
            self.theme_combo.append(key, self._tr(tr, en))
        if include_desktop:
            self.theme_combo.append("desktop", self._tr("Masaüstü temasını kullan", "Use desktop theme"))
        for key, tr, en in (("light", "Açık tema", "Light theme"), ("dark", "Koyu tema", "Dark theme")):
            self.theme_combo.append(key, self._tr(tr, en))
        if selected and self.theme_combo.get_active_id() is None:
            self.theme_combo.set_active_id(selected if selected != "desktop" or include_desktop else "default")

    def load_async(self, force: bool = False) -> None:
        if self._loaded and not force:
            return
        self._load_generation += 1
        generation = self._load_generation
        self.status.set_text(self._tr("Kilit ekranı durumu yükleniyor…", "Loading lock-screen status…"))

        def worker() -> None:
            try:
                status = self.theme_service.inspect()
                config = read_lock_power_config()
                capabilities = query_lock_power_capabilities()
                extension = get_lock_power_status()
                desktop_resource = self.theme_service._desktop_shell_resource(status.themes)
                GLib.idle_add(self._finish_async_load, generation, status, config, capabilities, extension, desktop_resource)
            except Exception as exc:
                GLib.idle_add(self._finish_async_error, generation, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_async_load(self, generation, status, config, capabilities, extension, desktop_resource) -> bool:
        if generation != self._load_generation:
            return False
        # Keep the existing rendering path as the single source of truth, while
        # avoiding synchronous discovery during application startup.
        self.reload((status, config, capabilities, extension, desktop_resource))
        return False

    def _finish_async_error(self, generation, message: str) -> bool:
        if generation == self._load_generation:
            self.status.set_text(message)
        return False

    def _theme_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._building or self._operation_busy or not combo.get_active_id() or not self.theme_status or not self.theme_status.supported:
            return
        dialog = Gtk.MessageDialog(
            transient_for=self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=self._tr("Kilit ekranı teması değiştirilsin mi?", "Change the lock-screen theme?"),
        )
        dialog.format_secondary_text(self._tr(
            "Sistem yapılandırması yedeklenerek güncellenir. Değişiklik için oturumu kapatıp açmanız gerekebilir.",
            "The system configuration will be backed up before updating. You may need to sign out and back in.",
        ))
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            self._building = True
            combo.set_active_id(self.theme_status.applied_mode)
            self._building = False
            return
        self._operation_busy = True
        self._operation_generation += 1
        generation = self._operation_generation
        mode = combo.get_active_id()
        combo.set_sensitive(False)
        self.status.set_text(self._tr("Tema uygulanıyor…", "Applying theme…"))

        def worker() -> None:
            try:
                result = self.theme_service.apply(mode)
                GLib.idle_add(self._finish_theme_operation, generation, result, "")
            except (OSError, RuntimeError, ValueError, PermissionError) as exc:
                GLib.idle_add(self._finish_theme_operation, generation, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_theme_operation(self, generation, result, error: str) -> bool:
        if generation != self._operation_generation:
            return False
        self._operation_busy = False
        if error:
            self.status.set_text(error)
            self.load_async(force=True)
        else:
            self.theme_status = result
            self.theme_combo.set_active_id(result.applied_mode)
            self.theme_combo.set_sensitive(True)
            self.status.set_text(self._tr("Tema uygulandı. Oturumu kapatıp yeniden açmanız gerekebilir.", "Theme applied. You may need to sign out and back in."))
        return False

    def _restore_theme(self, _button: Gtk.Button) -> None:
        if self._operation_busy:
            return
        self._operation_busy = True
        self._operation_generation += 1
        generation = self._operation_generation
        self.status.set_text(self._tr("Tema geri yükleniyor…", "Restoring theme…"))

        def worker() -> None:
            try:
                result = self.theme_service.restore()
                GLib.idle_add(self._finish_theme_operation, generation, result, "")
            except (OSError, RuntimeError, ValueError, PermissionError) as exc:
                GLib.idle_add(self._finish_theme_operation, generation, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _power_changed(self, switch: Gtk.Switch, _state: bool) -> None:
        if self._building:
            return
        self._save_power(enabled=bool(_state))

    def _option_changed(self, switch: Gtk.Switch, _state: bool, key: str) -> None:
        if self._building:
            return
        self._save_power(**{key: bool(_state)})

    def _save_power(self, **changes: object) -> None:
        previous = read_lock_power_config()
        config = dict(previous)
        config.update(changes)
        config.setdefault("enabled", False)
        config["labels"] = {
            "hibernate": self._tr("Hazırda Beklet", "Hibernate"),
            "reboot": self._tr("Yeniden Başlat", "Restart"),
            "poweroff": self._tr("Gücü Kapat", "Power off"),
        }
        for key in self.switches:
            config.setdefault(key, False)
        if self._operation_busy:
            return
        self._operation_busy = True
        self._operation_generation += 1
        generation = self._operation_generation
        self.status.set_text(self._tr("Güç eklentisi güncelleniyor…", "Updating power extension…"))
        for switch in self.switches.values():
            switch.set_sensitive(False)
        self.enabled.set_sensitive(False)

        def worker() -> None:
            message = ""
            success = False
            try:
                extension = get_lock_power_status()
                if config.get("enabled") is True:
                    if not extension.installed:
                        installed, message = install_lock_power_extension()
                        if not installed:
                            raise RuntimeError(message)
                        extension = get_lock_power_status()
                    if not extension.compatible:
                        raise RuntimeError(self._tr("GNOME Shell sürümü bu eklentiyle uyumlu değil.", "This GNOME Shell version is not compatible with this extension."))
                    write_lock_power_config(config)
                    if not extension.enabled:
                        enabled, message = enable_extension_by_uuid(LOCK_POWER_EXT_UUID)
                        if not enabled:
                            raise RuntimeError(message)
                else:
                    if extension.enabled:
                        disabled, message = disable_extension_by_uuid(LOCK_POWER_EXT_UUID)
                        if not disabled:
                            raise RuntimeError(message)
                    write_lock_power_config(config)
                success = True
            except (OSError, RuntimeError, ValueError) as exc:
                message = str(exc)
                try:
                    write_lock_power_config(previous)
                except OSError:
                    pass
            GLib.idle_add(self._finish_power_operation, generation, success, message)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_power_operation(self, generation: int, success: bool, message: str) -> bool:
        if generation != self._operation_generation:
            return False
        self._operation_busy = False
        self.load_async(force=True)
        self.status.set_text(
            self._tr("Eklenti ayarı kaydedildi; kilitleyip açarak doğrulayın.", "Extension setting saved; lock and unlock to verify.")
            if success else message
        )
        return False
