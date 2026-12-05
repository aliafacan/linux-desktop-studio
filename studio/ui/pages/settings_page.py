"""Comprehensive standalone Application Settings page controller."""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from preferences import (
    CONFIG_DIR,
    DISK_HEALTH_INTERVALS,
    AppPreferences,
)
from studio.core.app_inventory import find_sourcedock_command
from studio.core.atomic_io import atomic_write_text
from studio.core.capabilities import detect_capabilities
from studio.core.commands import which_binary
from studio.core.integration import CONTRACT_VERSION
from studio.desktop_preview import probe_portal_capabilities
from studio.ui.pages.lock_screen_page import LockScreenPageController
from studio.ui.components import section_title, setting_row, settings_group, status_badge
from studio.ui.presentation import StudioPageHeader


class SettingsPageController:
    """GTK3 controller for the standalone Settings destination."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._syncing = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _prefs(self) -> AppPreferences:
        return self.window.preferences

    def _save(self) -> None:
        self.window.preferences_store.save(self.window.preferences)

    def _build_ui(self) -> None:
        self.header = StudioPageHeader(
            self._tr("Ayarlar", "Settings"),
            self._tr(
                "Uygulama görünümünü, bildirimleri, disk izlemeyi, entegrasyonları ve yerel verileri yönetin.",
                "Manage app appearance, notifications, disk monitoring, integrations, and local data.",
            ),
        )
        self.container.pack_start(self.header, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_show_border(False)
        self.notebook.set_vexpand(True)
        self.container.pack_start(self.notebook, True, True, 0)

        self._tab_boxes: list[Gtk.Box] = []
        self._build_general_appearance_tab()
        self._build_notifications_monitoring_tab()
        self._build_integrations_tab()
        self._build_privacy_advanced_tab()
        self._build_lock_screen_tab()
        self.notebook.connect("switch-page", self._on_settings_tab_changed)
        self.refresh_values()

    def _on_settings_tab_changed(self, _notebook, _page, page_num: int) -> None:
        if page_num == self._lock_screen_tab_index and hasattr(self, "lock_screen_page"):
            self.lock_screen_page.load_async()

    def _make_two_col_tab(self, title_tr: str, title_en: str) -> tuple[Gtk.Box, Gtk.Box]:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(10)
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        cols.set_homogeneous(True)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        cols.pack_start(left, True, True, 0)
        cols.pack_start(right, True, True, 0)
        outer.pack_start(cols, False, False, 0)
        lbl = Gtk.Label(label=self._tr(title_tr, title_en))
        self.notebook.append_page(outer, lbl)
        self._tab_boxes.append(outer)
        return left, right

    def _build_general_appearance_tab(self) -> None:
        left, right = self._make_two_col_tab("Genel ve Görünüm", "General & Appearance")

        # Left: General
        left.pack_start(section_title(self._tr("Genel", "General")), False, False, 0)
        gen_group = settings_group()

        self.lang_combo = Gtk.ComboBoxText()
        self.lang_combo.append("tr", "Türkçe")
        self.lang_combo.append("en", "English")
        self.lang_combo.connect("changed", self._on_language_changed)
        gen_group.pack_start(setting_row(self._tr("Uygulama dili", "App language"), self.lang_combo), False, False, 0)

        self.start_page_combo = Gtk.ComboBoxText()
        for key, tr_l, en_l in (
            ("overview", "Genel Bakış", "Overview"),
            ("system_information", "Sistem Bilgileri", "System Information"),
            ("desktop_settings", "Masaüstü Ayarları", "Desktop Settings"),
            ("extensions", "GNOME Eklentileri", "GNOME Extensions"),
            ("power", "Güç Yönetimi", "Power Management"),
            ("disk_health", "Disk Sağlığı", "Disk Health"),
        ):
            self.start_page_combo.append(key, self._tr(tr_l, en_l))
        self.start_page_combo.connect("changed", self._on_start_page_changed)
        gen_group.pack_start(
            setting_row(self._tr("Başlangıç sayfası", "Start page"), self.start_page_combo),
            False,
            False,
            0,
        )

        self.remember_last_sw = Gtk.Switch()
        self.remember_last_sw.connect("state-set", self._on_bool_pref("remember_last_page"))
        gen_group.pack_start(
            setting_row(
                self._tr("Son açık sayfayı hatırla", "Remember last opened page"),
                self.remember_last_sw,
            ),
            False,
            False,
            0,
        )

        self.remember_size_sw = Gtk.Switch()
        self.remember_size_sw.connect("state-set", self._on_bool_pref("remember_window_size"))
        gen_group.pack_start(
            setting_row(
                self._tr("Pencere boyutunu hatırla", "Remember window size"),
                self.remember_size_sw,
                self._tr(
                    "Wayland oturumunda pencere konumu masaüstü yöneticisi tarafından belirlenir.",
                    "Under Wayland, window position is controlled by the compositor.",
                ),
            ),
            False,
            False,
            0,
        )
        left.pack_start(gen_group, False, False, 0)

        # Right: Appearance
        right.pack_start(section_title(self._tr("Görünüm", "Appearance")), False, False, 0)
        app_group = settings_group()

        self.theme_combo = Gtk.ComboBoxText()
        self.theme_combo.append("system", self._tr("Sistem Teması", "System Theme"))
        self.theme_combo.append("light", self._tr("Açık Tema", "Light Theme"))
        self.theme_combo.append("dark", self._tr("Koyu Tema", "Dark Theme"))
        self.theme_combo.connect("changed", self._on_theme_changed)
        app_group.pack_start(
            setting_row(
                self._tr("Uygulama teması", "App theme"),
                self.theme_combo,
                self._tr(
                    "Yalnızca Desktop Studio görünümünü değiştirir; GNOME sistem temasını değiştirmez.",
                    "Changes Desktop Studio only; does not modify the GNOME system theme.",
                ),
            ),
            False,
            False,
            0,
        )

        self.scale_combo = Gtk.ComboBoxText()
        for val, lbl in (("90", "%90"), ("100", "%100"), ("110", "%110"), ("125", "%125")):
            self.scale_combo.append(val, lbl)
        self.scale_combo.connect("changed", self._on_scale_changed)
        app_group.pack_start(
            setting_row(
                self._tr("Arayüz ölçeği", "Interface scale"),
                self.scale_combo,
                self._tr(
                    "GNOME metin ölçeğini veya fare imleci boyutunu değiştirmez.",
                    "Does not alter GNOME text scaling or mouse cursor size.",
                ),
            ),
            False,
            False,
            0,
        )

        self.density_combo = Gtk.ComboBoxText()
        self.density_combo.append("normal", self._tr("Normal", "Normal"))
        self.density_combo.append("compact", self._tr("Kompakt", "Compact"))
        self.density_combo.connect("changed", self._on_density_changed)
        app_group.pack_start(
            setting_row(self._tr("Liste yoğunluğu", "List density"), self.density_combo),
            False,
            False,
            0,
        )

        self.sidebar_combo = Gtk.ComboBoxText()
        self.sidebar_combo.append("auto", self._tr("Otomatik", "Auto"))
        self.sidebar_combo.append("expanded", self._tr("Geniş", "Expanded"))
        self.sidebar_combo.append("compact", self._tr("Dar", "Compact"))
        self.sidebar_combo.connect("changed", self._on_sidebar_changed)
        app_group.pack_start(
            setting_row(self._tr("Kenar çubuğu davranışı", "Sidebar behavior"), self.sidebar_combo),
            False,
            False,
            0,
        )
        right.pack_start(app_group, False, False, 0)

    def _build_notifications_monitoring_tab(self) -> None:
        left, right = self._make_two_col_tab("Bildirimler ve İzleme", "Notifications & Monitoring")

        # Left: Notifications
        left.pack_start(section_title(self._tr("Bildirimler", "Notifications")), False, False, 0)
        notif_group = settings_group()

        self.notify_success_sw = Gtk.Switch()
        self.notify_success_sw.connect("state-set", self._on_bool_pref("notify_success"))
        notif_group.pack_start(
            setting_row(self._tr("Başarılı işlem bildirimleri", "Success notifications"), self.notify_success_sw),
            False,
            False,
            0,
        )

        self.notify_info_sw = Gtk.Switch()
        self.notify_info_sw.connect("state-set", self._on_bool_pref("notify_info"))
        notif_group.pack_start(
            setting_row(self._tr("Bilgilendirme bildirimleri", "Info notifications"), self.notify_info_sw),
            False,
            False,
            0,
        )

        self.notify_dedupe_sw = Gtk.Switch()
        self.notify_dedupe_sw.connect("state-set", self._on_bool_pref("notify_dedupe"))
        notif_group.pack_start(
            setting_row(
                self._tr("Tekrarlanan bildirimleri birleştir", "Deduplicate repeated notifications"),
                self.notify_dedupe_sw,
            ),
            False,
            False,
            0,
        )

        adj = Gtk.Adjustment(value=4, lower=2, upper=15, step_increment=1)
        self.notify_timeout_spin = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        self.notify_timeout_spin.connect("value-changed", self._on_timeout_changed)
        notif_group.pack_start(
            setting_row(
                self._tr("Otomatik kapanma (saniye)", "Auto-dismiss (seconds)"),
                self.notify_timeout_spin,
                self._tr(
                    "Kritik uyarılar her zaman kullanıcı kapatana kadar görünür kalır.",
                    "Critical alerts always remain visible until dismissed.",
                ),
            ),
            False,
            False,
            0,
        )
        left.pack_start(notif_group, False, False, 0)

        # Right: Disk monitoring
        right.pack_start(section_title(self._tr("Disk İzleme", "Disk Monitoring")), False, False, 0)
        disk_group = settings_group()

        self.disk_interval_combo = Gtk.ComboBoxText()
        for mins in DISK_HEALTH_INTERVALS:
            lbl = self._tr("Kapalı", "Off") if mins == 0 else self._tr(f"Her {mins} dk", f"Every {mins} min")
            self.disk_interval_combo.append(str(mins), lbl)
        self.disk_interval_combo.connect("changed", self._on_disk_interval_changed)
        disk_group.pack_start(
            setting_row(
                self._tr("Ölçüm sıklığı", "Measurement interval"),
                self.disk_interval_combo,
                self._tr("Arka plan izleme varsayılan olarak kapalıdır.", "Background monitoring is disabled by default."),
            ),
            False,
            False,
            0,
        )

        self.disk_notify_sw = Gtk.Switch()
        self.disk_notify_sw.connect("state-set", self._on_bool_pref("disk_health_notifications"))
        disk_group.pack_start(
            setting_row(self._tr("Sağlık uyarıları", "Health alerts"), self.disk_notify_sw),
            False,
            False,
            0,
        )

        self.disk_nowake_sw = Gtk.Switch()
        self.disk_nowake_sw.connect("state-set", self._on_bool_pref("disk_health_no_wakeup"))
        disk_group.pack_start(
            setting_row(
                self._tr("Beklemedeki HDD'leri uyandırma", "Do not wake standby HDDs"),
                self.disk_nowake_sw,
            ),
            False,
            False,
            0,
        )
        right.pack_start(disk_group, False, False, 0)

    def _build_integrations_tab(self) -> None:
        left, right = self._make_two_col_tab("Entegrasyonlar", "Integrations")

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.pack_start(section_title(self._tr("Sistem Entegrasyonları", "System Integrations")), True, True, 0)
        check_btn = Gtk.Button(label=self._tr("Entegrasyonları Denetle", "Check Integrations"))
        check_btn.connect("clicked", lambda _b: self._refresh_integrations())
        head.pack_end(check_btn, False, False, 0)
        left.pack_start(head, False, False, 0)

        self.integrations_group = settings_group()
        left.pack_start(self.integrations_group, False, False, 0)

        right.pack_start(section_title(self._tr("Araçlar ve Portal Desteği", "Tools & Portal Support")), False, False, 0)
        self.tools_group = settings_group()
        right.pack_start(self.tools_group, False, False, 0)
        self._refresh_integrations()

    def _refresh_integrations(self) -> None:
        for grp in (self.integrations_group, self.tools_group):
            for ch in list(grp.get_children()):
                grp.remove(ch)

        caps = detect_capabilities()
        sd_cmd = find_sourcedock_command()
        shot_ok, cast_ok = probe_portal_capabilities()

        left_items = (
            (
                "SourceDock",
                self._tr("Kurulu", "Installed") if sd_cmd else self._tr("Kurulu değil", "Not installed"),
                "success" if sd_cmd else "neutral",
                " ".join(sd_cmd) if sd_cmd else self._tr("Uygulama kataloğu için isteğe bağlı", "Optional app catalog"),
            ),
            (
                self._tr("Entegrasyon Sözleşmesi", "Integration Contract"),
                f"v{CONTRACT_VERSION}",
                "info",
                self._tr("Tek pencere ve deep-link yönlendirme", "Single-window & deep-link routing"),
            ),
            (
                "GNOME Shell",
                caps.gnome_shell_version or self._tr("Algılanmadı", "Not detected"),
                "success" if caps.gnome_shell_version else "neutral",
                f"{self._tr('Oturum', 'Session')}: {caps.session_type}",
            ),
            (
                "gnome-extensions",
                self._tr("Kullanılabilir", "Available") if caps.gnome_extensions_cli else self._tr("Yok", "Missing"),
                "success" if caps.gnome_extensions_cli else "neutral",
                "",
            ),
        )
        for title, st_text, role, desc in left_items:
            self.integrations_group.pack_start(
                setting_row(title, status_badge(st_text, role=role), desc),
                False,
                False,
                0,
            )

        tools_items = (
            ("UDisks2", bool(which_binary("udisksctl"))),
            ("smartmontools (smartctl)", bool(which_binary("smartctl"))),
            ("nvme-cli (nvme)", bool(which_binary("nvme"))),
            ("Flatpak", bool(which_binary("flatpak"))),
            ("XDG Screenshot Portal", shot_ok),
            ("XDG ScreenCast Portal", cast_ok),
        )
        for name, available in tools_items:
            st = self._tr("Etkin", "Available") if available else self._tr("Kurulu değil", "Unavailable")
            self.tools_group.pack_start(
                setting_row(name, status_badge(st, role="success" if available else "neutral")),
                False,
                False,
                0,
            )
        self.integrations_group.show_all()
        self.tools_group.show_all()

    def _build_privacy_advanced_tab(self) -> None:
        left, right = self._make_two_col_tab("Gizlilik ve Gelişmiş", "Privacy & Advanced")

        left.pack_start(section_title(self._tr("Gizlilik ve Yerel Veriler", "Privacy & Local Data")), False, False, 0)
        priv_group = settings_group()

        self.redact_sw = Gtk.Switch()
        self.redact_sw.connect("state-set", self._on_bool_pref("redact_diagnostic_reports"))
        priv_group.pack_start(
            setting_row(
                self._tr("Tanılama raporlarını maskele", "Redact diagnostic reports"),
                self.redact_sw,
                self._tr("Dışa aktarılan raporlarda seri numarası ve kullanıcı yollarını gizler.", "Masks serial numbers and user paths in exported reports."),
            ),
            False,
            False,
            0,
        )

        clear_hist_btn = Gtk.Button(label=self._tr("Geçmişi Temizle", "Clear History"))
        clear_hist_btn.get_style_context().add_class("destructive-action")
        clear_hist_btn.connect("clicked", self._on_clear_history)
        priv_group.pack_start(
            setting_row(
                self._tr("Yerel işlem geçmişi", "Local action history"),
                clear_hist_btn,
                self._tr("Çalışma alanı profilleri ve disk sağlığı geçmişi silinmez.", "Workspace profiles and disk health history are preserved."),
            ),
            False,
            False,
            0,
        )

        export_prefs_btn = Gtk.Button(label=self._tr("Dışa Aktar", "Export"))
        export_prefs_btn.connect("clicked", self._on_export_preferences)
        priv_group.pack_start(
            setting_row(self._tr("Uygulama tercihlerini dışa aktar", "Export app preferences"), export_prefs_btn),
            False,
            False,
            0,
        )
        left.pack_start(priv_group, False, False, 0)

        right.pack_start(section_title(self._tr("Gelişmiş", "Advanced")), False, False, 0)
        adv_group = settings_group()

        open_cfg_btn = Gtk.Button(label=self._tr("Klasörü Aç", "Open Folder"))
        open_cfg_btn.connect("clicked", lambda _b: subprocess.Popen(["xdg-open", CONFIG_DIR]))
        adv_group.pack_start(
            setting_row(self._tr("Yapılandırma klasörü", "Configuration folder"), open_cfg_btn, CONFIG_DIR),
            False,
            False,
            0,
        )

        reset_prefs_btn = Gtk.Button(label=self._tr("Varsayılana Döndür", "Reset Defaults"))
        reset_prefs_btn.connect("clicked", self._on_reset_preferences)
        adv_group.pack_start(
            setting_row(
                self._tr("Uygulama tercihlerini sıfırla", "Reset app preferences"),
                reset_prefs_btn,
                self._tr("Profiller ve disk geçmişi korunur.", "Profiles and disk history are kept intact."),
            ),
            False,
            False,
            0,
        )
        right.pack_start(adv_group, False, False, 0)

    def _build_lock_screen_tab(self) -> None:
        """Keep lock-screen controls with the rest of the app configuration."""
        self.lock_screen_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.lock_screen_box.set_margin_top(10)
        self._lock_screen_tab_index = self.notebook.append_page(
            self.lock_screen_box,
            Gtk.Label(label=self._tr("Kilit Ekranı", "Lock Screen")),
        )
        self.lock_screen_page = LockScreenPageController(self.window, self.lock_screen_box)

    def refresh_values(self) -> None:
        self._syncing = True
        p = self._prefs()
        self.lang_combo.set_active_id(p.language)
        self.start_page_combo.set_active_id(p.start_page)
        self.remember_last_sw.set_active(p.remember_last_page)
        self.remember_size_sw.set_active(p.remember_window_size)
        self.theme_combo.set_active_id(p.theme)
        self.scale_combo.set_active_id(p.scale)
        self.density_combo.set_active_id(p.list_density)
        self.sidebar_combo.set_active_id(p.sidebar_mode)
        self.notify_success_sw.set_active(p.notify_success)
        self.notify_info_sw.set_active(p.notify_info)
        self.notify_dedupe_sw.set_active(p.notify_dedupe)
        self.notify_timeout_spin.set_value(p.notify_timeout_sec)
        self.disk_interval_combo.set_active_id(str(p.disk_health_interval))
        self.disk_notify_sw.set_active(p.disk_health_notifications)
        self.disk_nowake_sw.set_active(p.disk_health_no_wakeup)
        self.redact_sw.set_active(p.redact_diagnostic_reports)
        self._syncing = False

    def refresh_texts(self) -> None:
        # Most settings labels are created from _tr() during construction.
        # Rebuilding this self-contained page ensures a language change also
        # updates tab labels, combo entries, descriptions, and lock-screen UI.
        for child in list(self.container.get_children()):
            self.container.remove(child)
            child.destroy()
        self._build_ui()

    def _on_bool_pref(self, attr: str):
        def handler(_sw: Gtk.Switch, state: bool) -> bool:
            if not self._syncing:
                setattr(self._prefs(), attr, bool(state))
                self._save()
            return False

        return handler

    def _on_language_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().language = val
            self._save()
            self.window._refresh_texts()

    def _on_start_page_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().start_page = val
            self._save()

    def _on_theme_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().theme = val
            self._save()
            self.window._apply_theme()

    def _on_scale_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().scale = val
            self._save()
            self.window._apply_theme()

    def _on_density_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().list_density = val
            self._save()

    def _on_sidebar_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val:
            self._prefs().sidebar_mode = val
            self._save()
            if val == "compact":
                self.window._sidebar_collapsed_override = True
                self.window._set_sidebar_compact(True)
            elif val == "expanded":
                self.window._sidebar_collapsed_override = False
                self.window._set_sidebar_compact(False)
            else:
                self.window._sidebar_collapsed_override = None

    def _on_timeout_changed(self, spin: Gtk.SpinButton) -> None:
        if not self._syncing:
            self._prefs().notify_timeout_sec = int(spin.get_value())
            self._save()

    def _on_disk_interval_changed(self, combo: Gtk.ComboBoxText) -> None:
        val = combo.get_active_id()
        if not self._syncing and val is not None:
            self._prefs().disk_health_interval = int(val)
            self._save()

    def _on_clear_history(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr("İşlem geçmişi temizlensin mi?", "Clear local action history?"),
        )
        dlg.format_secondary_text(
            self._tr(
                "Bu işlem yalnızca yerel işlem geçmişini temizler; profiller ve disk sağlığı geçmişi korunur.",
                "This clears local action history only; workspace profiles and disk health history remain intact.",
            )
        )
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            self.window.history_store.clear()
            if hasattr(self.window, "history_page"):
                self.window.history_page.reload()
            if hasattr(self.window, "toast_manager"):
                self.window.toast_manager.notify(
                    self._tr("İşlem geçmişi temizlendi.", "Action history cleared."),
                    severity="success",
                )

    def _on_export_preferences(self, _btn: Gtk.Button) -> None:
        dlg = Gtk.FileChooserDialog(
            title=self._tr("Tercihleri Dışa Aktar", "Export Preferences"),
            transient_for=self.window,
            action=Gtk.FileChooserAction.SAVE,
        )
        dlg.add_buttons(
            self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL,
            self._tr("Kaydet", "Save"), Gtk.ResponseType.ACCEPT,
        )
        dlg.set_current_name("desktop-studio-preferences.json")
        resp = dlg.run()
        dest = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.ACCEPT and dest:
            atomic_write_text(Path(dest), json.dumps(asdict(self._prefs()), indent=2, ensure_ascii=False), mode=0o600)
            if hasattr(self.window, "toast_manager"):
                self.window.toast_manager.notify(
                    self._tr("Tercihler dışa aktarıldı.", "Preferences exported."),
                    severity="success",
                )

    def _on_reset_preferences(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=self._tr("Uygulama tercihleri sıfırlansın mı?", "Reset application preferences?"),
        )
        dialog.format_secondary_text(self._tr(
            "Dil, tema ve görünüm tercihleri varsayılana döner. Sistem dosyaları, profiller ve eklenti ayarları değiştirilmez.",
            "Language, theme, and appearance preferences will be reset. System files, profiles, and extension settings are not changed.",
        ))
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return
        lang = self._lang()
        self.window.preferences = AppPreferences(language=lang)
        self._save()
        self.refresh_values()
        self.window._apply_theme()
        self.window._refresh_texts()
        if hasattr(self.window, "toast_manager"):
            self.window.toast_manager.notify(
                self._tr("Tercihler varsayılana döndürüldü.", "Preferences reset to defaults."),
                severity="info",
            )
