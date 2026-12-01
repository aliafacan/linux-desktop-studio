"""Power Management & Hibernation page controller."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from zorin_ui.gtk3 import inline_banner, page_header

from studio.core.history import ActionHistoryStore
from studio.power.advanced_config import (
    PRIVILEGED_GRUB_WRITE_ENABLED,
    PowerBackupStore,
    apply_grub_and_initramfs,
    build_swapfile_plan,
    plan_grub_resume_update,
    rollback_latest_backup,
)
from studio.power.extension_manager import (
    ExtensionStatus,
    HIBERNATE_EXT_LICENSE,
    HIBERNATE_EXT_NAME,
    HIBERNATE_EXT_REPO,
    HIBERNATE_EXT_UUID,
    disable_extension,
    enable_extension,
    get_extension_status,
    install_extension,
    uninstall_extension,
)
from studio.power.polkit_manager import (
    PolkitRuleStatus,
    build_polkit_rule,
    get_polkit_rule_status,
    install_polkit_rule,
    remove_polkit_rule,
)
from studio.power.profiles_sleep import (
    PowerProfileStatus,
    SleepTimerSettings,
    classify_hibernate_readiness,
    get_power_profile_status,
    get_sleep_timer_settings,
    set_power_profile,
)
from studio.power.readiness import (
    PowerReadinessReport,
    collect_power_readiness,
    trigger_power_action,
)
from studio.ui.components import metric_card, responsive_flowbox, status_badge


def localize_dbus_capability(value: str, lang: str = "tr") -> tuple[str, str]:
    """Map logind Can* response ('yes'|'no'|'challenge'|'na'|'unavailable') to (label, role)."""
    v = (value or "").strip().lower()
    tr = lang == "tr"
    if v == "yes":
        return ("Hazır" if tr else "Available", "success")
    if v == "challenge":
        return ("Yetki Gerekli" if tr else "Auth Required", "warning")
    if v in {"no", "na"}:
        return ("Desteklenmiyor" if tr else "Unsupported", "neutral")
    return ("Erişilemiyor" if tr else "Unavailable", "error")


class PowerPageController:
    """UI controller for the Power Management & Hibernation page."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore | None = None) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.report: PowerReadinessReport | None = None
        self.ext_status: ExtensionStatus | None = None
        self.polkit_status: PolkitRuleStatus | None = None
        self.power_profile_status: PowerProfileStatus | None = None
        self.sleep_settings: SleepTimerSettings | None = None
        self._has_loaded = False
        self._loading = False
        self._fixture_mode = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = page_header(
            self._tr("Güç Yönetimi", "Power Management"),
            self._tr(
                "Hazırda bekletme (Hibernate), Hibrit Uyku, GNOME eklentisi, Polkit izinleri ve sistem hazırlık denetimi.",
                "Manage Hibernation, Hybrid Sleep, GNOME extension, Polkit rules, and system readiness.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.banner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.banner_box, False, False, 0)

        # Summary metric cards
        self.summary_flow = responsive_flowbox(spacing=10, max_per_line=4)
        self.summary_flow.set_homogeneous(True)
        self.container.pack_start(self.summary_flow, False, False, 0)

        # Section 1: Readiness Checks Card
        self.readiness_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.readiness_card.get_style_context().add_class("kit-card")
        self.readiness_title = Gtk.Label(xalign=0)
        self.readiness_title.get_style_context().add_class("kit-section-title")
        self.readiness_card.pack_start(self.readiness_title, False, False, 0)
        self.readiness_grid = Gtk.Grid(column_spacing=16, row_spacing=8)
        self.readiness_card.pack_start(self.readiness_grid, False, False, 0)
        self.container.pack_start(self.readiness_card, False, False, 0)

        # Section 2: Hibernate Status Button GNOME Extension Card
        self.ext_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.ext_card.get_style_context().add_class("kit-card")
        self.ext_title = Gtk.Label(xalign=0)
        self.ext_title.get_style_context().add_class("kit-section-title")
        self.ext_card.pack_start(self.ext_title, False, False, 0)

        self.ext_desc = Gtk.Label(xalign=0)
        self.ext_desc.set_line_wrap(True)
        self.ext_desc.get_style_context().add_class("dim-label")
        self.ext_card.pack_start(self.ext_desc, False, False, 0)

        self.ext_status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.ext_card.pack_start(self.ext_status_row, False, False, 0)

        self.ext_actions = responsive_flowbox(spacing=8, max_per_line=4)
        self.ext_install_btn = Gtk.Button(label=self._tr("Kur", "Install"))
        self.ext_install_btn.get_style_context().add_class("suggested-action")
        self.ext_install_btn.connect("clicked", self._on_ext_install)
        self.ext_enable_btn = Gtk.Button(label=self._tr("Etkinleştir", "Enable"))
        self.ext_enable_btn.connect("clicked", self._on_ext_enable)
        self.ext_disable_btn = Gtk.Button(label=self._tr("Devre Dışı Bırak", "Disable"))
        self.ext_disable_btn.connect("clicked", self._on_ext_disable)
        self.ext_remove_btn = Gtk.Button(label=self._tr("Kaldır", "Uninstall"))
        self.ext_remove_btn.get_style_context().add_class("destructive-action")
        self.ext_remove_btn.connect("clicked", self._on_ext_uninstall)
        for b in (self.ext_install_btn, self.ext_enable_btn, self.ext_disable_btn, self.ext_remove_btn):
            self.ext_actions.add(b)
        self.ext_manage_btn = Gtk.Button(label=self._tr("Tüm Eklentiler", "All Extensions"))
        self.ext_manage_btn.connect("clicked", lambda _b: self.window._navigate_to("extensions"))
        self.ext_actions.add(self.ext_manage_btn)
        self.ext_card.pack_start(self.ext_actions, False, False, 0)
        self.container.pack_start(self.ext_card, False, False, 0)

        # Section 2.5: Power Profiles & Sleep Timers
        self.profiles_sleep_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.profiles_sleep_card.get_style_context().add_class("kit-card")
        self.profiles_sleep_title = Gtk.Label(
            label=self._tr("Güç Profilleri ve Uyku Ayarları", "Power Profiles & Sleep Timers"),
            xalign=0,
        )
        self.profiles_sleep_title.get_style_context().add_class("kit-section-title")
        self.profiles_sleep_card.pack_start(self.profiles_sleep_title, False, False, 0)
        self.profiles_sleep_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.profiles_sleep_card.pack_start(self.profiles_sleep_body, False, False, 0)
        self.container.pack_start(self.profiles_sleep_card, False, False, 0)

        # Section 3: Power Actions & Polkit Permissions
        self.actions_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.actions_card.get_style_context().add_class("kit-card")
        self.actions_title = Gtk.Label(xalign=0)
        self.actions_title.get_style_context().add_class("kit-section-title")
        self.actions_card.pack_start(self.actions_title, False, False, 0)

        power_row = responsive_flowbox(spacing=8, max_per_line=3)
        self.btn_hibernate = Gtk.Button(label=self._tr("Hazırda Beklet", "Hibernate"))
        self.btn_hibernate.connect("clicked", lambda _b: self._confirm_power_action("hibernate"))
        self.btn_hybrid = Gtk.Button(label=self._tr("Hibrit Uyku", "Hybrid Sleep"))
        self.btn_hybrid.connect("clicked", lambda _b: self._confirm_power_action("hybrid-sleep"))
        self.btn_sth = Gtk.Button(label=self._tr("Askıdan Hazırda Beklet", "Suspend Then Hibernate"))
        self.btn_sth.connect("clicked", lambda _b: self._confirm_power_action("suspend-then-hibernate"))
        for b in (self.btn_hibernate, self.btn_hybrid, self.btn_sth):
            power_row.add(b)
        self.actions_card.pack_start(power_row, False, False, 0)

        self.polkit_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.polkit_label = Gtk.Label(xalign=0)
        self.polkit_label.get_style_context().add_class("dim-label")
        self.polkit_row.pack_start(self.polkit_label, True, True, 0)
        self.polkit_grant_btn = Gtk.Button(label=self._tr("Polkit İznini Yapılandır", "Configure Polkit Rule"))
        self.polkit_grant_btn.connect("clicked", self._on_configure_polkit)
        self.polkit_remove_btn = Gtk.Button(label=self._tr("Polkit İznini Kaldır", "Remove Polkit Rule"))
        self.polkit_remove_btn.connect("clicked", self._on_remove_polkit)
        self.polkit_row.pack_end(self.polkit_remove_btn, False, False, 0)
        self.polkit_row.pack_end(self.polkit_grant_btn, False, False, 0)
        self.actions_card.pack_start(self.polkit_row, False, False, 0)
        self.container.pack_start(self.actions_card, False, False, 0)

        # Section 4: Advanced Configuration (Never auto-applied!) & Rollback
        self.adv_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.adv_card.get_style_context().add_class("kit-card")
        self.adv_title = Gtk.Label(xalign=0)
        self.adv_title.get_style_context().add_class("kit-section-title")
        self.adv_card.pack_start(self.adv_title, False, False, 0)

        self.adv_desc = Gtk.Label(xalign=0)
        self.adv_desc.set_line_wrap(True)
        self.adv_desc.get_style_context().add_class("dim-label")
        self.adv_card.pack_start(self.adv_desc, False, False, 0)

        adv_btns = responsive_flowbox(spacing=8, max_per_line=3)
        self.adv_plan_btn = Gtk.Button(label=self._tr("Swap / GRUB / initramfs Yapılandır", "Configure Swap / GRUB / initramfs"))
        self.adv_plan_btn.connect("clicked", self._on_open_advanced_dialog)
        self.adv_rollback_btn = Gtk.Button(label=self._tr("Son Yedeği Geri Al", "Rollback Latest Backup"))
        self.adv_rollback_btn.connect("clicked", self._on_rollback_backup)
        adv_btns.add(self.adv_plan_btn)
        adv_btns.add(self.adv_rollback_btn)
        self.adv_card.pack_start(adv_btns, False, False, 0)
        self.container.pack_start(self.adv_card, False, False, 0)

        self._render_all()

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Güç Yönetimi", "Power Management"),
            self._tr(
                "Hazırda bekletme (Hibernate), Hibrit Uyku, GNOME eklentisi, Polkit izinleri ve sistem hazırlık denetimi.",
                "Manage Hibernation, Hybrid Sleep, GNOME extension, Polkit rules, and system readiness.",
            ),
        )
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.ext_install_btn.set_label(self._tr("Kur", "Install"))
        self.ext_enable_btn.set_label(self._tr("Etkinleştir", "Enable"))
        self.ext_disable_btn.set_label(self._tr("Devre Dışı Bırak", "Disable"))
        self.ext_remove_btn.set_label(self._tr("Kaldır", "Uninstall"))
        self.btn_hibernate.set_label(self._tr("Hazırda Beklet", "Hibernate"))
        self.btn_hybrid.set_label(self._tr("Hibrit Uyku", "Hybrid Sleep"))
        self.btn_sth.set_label(self._tr("Askıdan Hazırda Beklet", "Suspend Then Hibernate"))
        self.polkit_grant_btn.set_label(self._tr("Polkit İznini Yapılandır", "Configure Polkit Rule"))
        self.polkit_remove_btn.set_label(self._tr("Polkit İznini Kaldır", "Remove Polkit Rule"))
        self.adv_plan_btn.set_label(self._tr("Swap / GRUB / initramfs Yapılandır", "Configure Swap / GRUB / initramfs"))
        self.adv_rollback_btn.set_label(self._tr("Son Yedeği Geri Al", "Rollback Latest Backup"))
        self._render_all()

    def reload_async(self) -> None:
        if self._fixture_mode or self._loading:
            return
        self._loading = True
        self.refresh_btn.set_sensitive(False)

        def worker() -> None:
            report = collect_power_readiness()
            ext = get_extension_status()
            polkit = get_polkit_rule_status()
            p_prof = get_power_profile_status()
            s_timers = get_sleep_timer_settings()
            GLib.idle_add(self._on_loaded, report, ext, polkit, p_prof, s_timers)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(
        self,
        report: PowerReadinessReport,
        ext: ExtensionStatus,
        polkit: PolkitRuleStatus,
        power_profile_status: PowerProfileStatus | None = None,
        sleep_settings: SleepTimerSettings | None = None,
    ) -> bool:
        self._loading = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.report = report
        self.ext_status = ext
        self.polkit_status = polkit
        self.power_profile_status = power_profile_status
        self.sleep_settings = sleep_settings
        self._render_all()
        return False

    def _render_all(self) -> None:
        self._render_summary()
        self._render_readiness()
        self._render_extension()
        self._render_profiles_and_sleep()
        self._render_polkit_and_advanced()

    def _render_summary(self) -> None:
        for child in list(self.summary_flow.get_children()):
            self.summary_flow.remove(child)

        if not self._has_loaded or self.report is None:
            vals = ("—", "—", "—", "—")
        else:
            caps = self.report.capabilities
            h_lbl, _ = localize_dbus_capability(caps.can_hibernate, self._lang())
            hy_lbl, _ = localize_dbus_capability(caps.can_hybrid_sleep, self._lang())
            st_lbl, _ = localize_dbus_capability(caps.can_suspend_then_hibernate, self._lang())
            ext_lbl = (
                self._tr("Etkin", "Enabled")
                if (self.ext_status and self.ext_status.enabled)
                else (
                    self._tr("Kurulu", "Installed")
                    if (self.ext_status and self.ext_status.installed)
                    else self._tr("Kurulu Değil", "Not Installed")
                )
            )
            vals = (h_lbl, hy_lbl, st_lbl, ext_lbl)

        cards = (
            (self._tr("Hazırda Beklet", "Hibernate"), vals[0], "system-shutdown-symbolic"),
            (self._tr("Hibrit Uyku", "Hybrid Sleep"), vals[1], "weather-clear-night-symbolic"),
            (self._tr("Askıdan Beklet", "Suspend-Hibernate"), vals[2], "document-open-recent-symbolic"),
            (self._tr("GNOME Eklentisi", "GNOME Extension"), vals[3], "application-x-addon-symbolic"),
        )
        for title, val, icon_n in cards:
            self.summary_flow.add(metric_card(title, val, icon_name=icon_n))
        self.summary_flow.show_all()

    def _render_readiness(self) -> None:
        self.readiness_title.set_text(
            self._tr("Sistem Hazırlık Denetimi", "System Readiness Checks")
        )
        for child in list(self.readiness_grid.get_children()):
            self.readiness_grid.remove(child)

        if not self._has_loaded or self.report is None:
            lbl = Gtk.Label(label=self._tr("Denetim verileri yükleniyor...", "Loading readiness checks..."), xalign=0)
            lbl.get_style_context().add_class("dim-label")
            self.readiness_grid.attach(lbl, 0, 0, 1, 1)
            self.readiness_grid.show_all()
            return

        r = self.report
        mem = r.memory_swap
        if mem.zram_only:
            swap_badge = status_badge(self._tr("Yalnızca ZRAM (Yetersiz)", "ZRAM Only (Insufficient)"), role="error")
        elif mem.sufficient_for_hibernate:
            swap_badge = status_badge(
                f"{mem.swap_gib} GiB / {mem.ram_gib} GiB RAM",
                role="success",
            )
        else:
            swap_badge = status_badge(
                f"{mem.swap_gib} GiB < {mem.ram_gib} GiB RAM",
                role="warning",
            )

        sb_map = {
            "enabled": (self._tr("Etkin (Kısıtlayabilir)", "Enabled (May Restrict)"), "warning"),
            "disabled": (self._tr("Devre Dışı", "Disabled"), "success"),
            "unsupported": (self._tr("EFI Yok / Desteklenmiyor", "Non-EFI / Unsupported"), "neutral"),
            "unknown": (self._tr("Bilinmiyor", "Unknown"), "neutral"),
        }
        sb_txt, sb_role = sb_map.get(r.secure_boot.state, (r.secure_boot.state, "neutral"))

        res_badge = status_badge(
            r.kernel_resume.resume_target if r.kernel_resume.has_resume_param else self._tr("Tanımlı Değil", "Not Configured"),
            role="success" if r.kernel_resume.has_resume_param else "warning",
        )

        if not r.nvidia.nvidia_present:
            nv_badge = status_badge(self._tr("NVIDIA Algılanmadı", "No NVIDIA GPU"), role="neutral")
        elif r.nvidia.all_enabled:
            nv_badge = status_badge(self._tr("Servisler Etkin", "Services Enabled"), role="success")
        else:
            nv_badge = status_badge(self._tr("Eksik Güç Servisleri", "Missing Power Services"), role="warning")

        rows = (
            (self._tr("RAM ve Swap Kapasitesi:", "RAM & Swap Capacity:"), swap_badge),
            (self._tr("Secure Boot Durumu:", "Secure Boot State:"), status_badge(sb_txt, role=sb_role)),
            (self._tr("Kernel Resume Parametresi:", "Kernel Resume Parameter:"), res_badge),
            (self._tr("NVIDIA Güç Servisleri:", "NVIDIA Power Services:"), nv_badge),
        )
        for idx, (k_txt, badge) in enumerate(rows):
            kl = Gtk.Label(label=k_txt, xalign=0)
            kl.get_style_context().add_class("dim-label")
            self.readiness_grid.attach(kl, 0, idx, 1, 1)
            self.readiness_grid.attach(badge, 1, idx, 1, 1)
        self.readiness_grid.show_all()

    def _render_extension(self) -> None:
        self.ext_title.set_text(
            f"{HIBERNATE_EXT_NAME} ({HIBERNATE_EXT_UUID})"
        )
        self.ext_desc.set_text(
            self._tr(
                f"Açık kaynak GNOME Shell eklentisi • Lisans: {HIBERNATE_EXT_LICENSE} • Kaynak: {HIBERNATE_EXT_REPO}",
                f"Open-source GNOME Shell extension • License: {HIBERNATE_EXT_LICENSE} • Source: {HIBERNATE_EXT_REPO}",
            )
        )
        for child in list(self.ext_status_row.get_children()):
            self.ext_status_row.remove(child)

        ext = self.ext_status
        if ext is None:
            self.ext_status_row.pack_start(status_badge("—", role="neutral"), False, False, 0)
            for b in (self.ext_install_btn, self.ext_enable_btn, self.ext_disable_btn, self.ext_remove_btn):
                b.set_sensitive(False)
        else:
            if ext.installed:
                st_lbl = self._tr("Etkin", "Enabled") if ext.enabled else self._tr("Devre Dışı", "Disabled")
                st_role = "success" if ext.enabled else "neutral"
                self.ext_status_row.pack_start(status_badge(st_lbl, role=st_role), False, False, 0)
                if ext.gnome_shell_version:
                    compat_lbl = (
                        self._tr(f"GNOME {ext.gnome_shell_version} Uyumlu", f"GNOME {ext.gnome_shell_version} Compatible")
                        if ext.compatible
                        else self._tr(f"GNOME {ext.gnome_shell_version} Uyumsuz", f"GNOME {ext.gnome_shell_version} Incompatible")
                    )
                    self.ext_status_row.pack_start(
                        status_badge(compat_lbl, role="info" if ext.compatible else "warning"),
                        False,
                        False,
                        0,
                    )
            else:
                self.ext_status_row.pack_start(
                    status_badge(self._tr("Kurulu Değil", "Not Installed"), role="neutral"),
                    False,
                    False,
                    0,
                )
            self.ext_install_btn.set_sensitive(not ext.installed)
            self.ext_enable_btn.set_sensitive(ext.installed and not ext.enabled)
            self.ext_disable_btn.set_sensitive(ext.installed and ext.enabled)
            self.ext_remove_btn.set_sensitive(ext.installed and not ext.is_system)
        self.ext_status_row.show_all()

    def _render_profiles_and_sleep(self) -> None:
        self.profiles_sleep_title.set_text(
            self._tr("Güç Profilleri ve Uyku Ayarları", "Power Profiles & Sleep Timers")
        )
        for child in list(self.profiles_sleep_body.get_children()):
            self.profiles_sleep_body.remove(child)

        p = self.power_profile_status
        if p is None:
            self.profiles_sleep_body.pack_start(
                Gtk.Label(label=self._tr("Yükleniyor...", "Loading..."), xalign=0),
                False,
                False,
                0,
            )
        else:
            backend_lbl = Gtk.Label(
                label=self._tr(f"Altyapı: {p.backend}", f"Backend: {p.backend}"),
                xalign=0,
            )
            backend_lbl.get_style_context().add_class("kit-caption")
            self.profiles_sleep_body.pack_start(backend_lbl, False, False, 0)
            if p.conflict_note:
                self.profiles_sleep_body.pack_start(inline_banner(p.conflict_note, role="warning"), False, False, 0)
            if p.backend == "power-profiles-daemon" and p.available_profiles:
                btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                for prof in p.available_profiles:
                    tbtn = Gtk.ToggleButton(label=prof)
                    tbtn.set_active(prof == p.active_profile)
                    tbtn.connect("clicked", self._on_select_power_profile, prof)
                    btn_row.pack_start(tbtn, False, False, 0)
                self.profiles_sleep_body.pack_start(btn_row, False, False, 0)

        st = self.sleep_settings
        if st is not None:
            idle_txt = f"{st.idle_delay_sec}s" if st.idle_delay_sec is not None else self._tr("Desteklenmiyor", "Unsupported")
            ac_txt = f"{st.ac_sleep_type} ({st.ac_sleep_timeout_sec}s)" if st.ac_sleep_type else self._tr("Desteklenmiyor", "Unsupported")
            bat_txt = f"{st.battery_sleep_type} ({st.battery_sleep_timeout_sec}s)" if st.battery_sleep_type else self._tr("Desteklenmiyor", "Unsupported")
            sleep_lbl = Gtk.Label(
                label=self._tr(
                    f"Ekran boşta: {idle_txt}  •  AC: {ac_txt}  •  Batarya: {bat_txt}",
                    f"Screen idle: {idle_txt}  •  AC: {ac_txt}  •  Battery: {bat_txt}",
                ),
                xalign=0,
            )
            sleep_lbl.get_style_context().add_class("kit-caption")
            self.profiles_sleep_body.pack_start(sleep_lbl, False, False, 0)

        if self.report is not None:
            readiness_cls = classify_hibernate_readiness(
                can_hibernate=self.report.capabilities.can_hibernate,
                has_resume_param=bool(self.report.kernel_resume.has_resume_param),
                swap_sufficient=bool(self.report.memory_swap.sufficient_for_hibernate),
                secure_boot_enabled=(self.report.secure_boot.state == "enabled"),
            )
            cls_map = {
                "ready": (self._tr("Hazır", "Ready"), "success"),
                "config_required": (self._tr("Ek Yapılandırma Gerekli", "Config Required"), "warning"),
                "auth_required": (self._tr("Yetki Gerekli", "Auth Required"), "info"),
                "unsupported": (self._tr("Desteklenmiyor", "Unsupported"), "neutral"),
                "unverified": (self._tr("Doğrulanamadı", "Unverified"), "neutral"),
            }
            c_txt, c_role = cls_map.get(readiness_cls, (readiness_cls, "neutral"))
            cls_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            cls_row.pack_start(Gtk.Label(label=self._tr("Hazırda Bekletme Sınıflandırması:", "Hibernation Classification:"), xalign=0), False, False, 0)
            cls_row.pack_start(status_badge(c_txt, role=c_role), False, False, 0)
            self.profiles_sleep_body.pack_start(cls_row, False, False, 0)

        self.profiles_sleep_body.show_all()

    def _on_select_power_profile(self, btn: Gtk.ToggleButton, profile: str) -> None:
        if not btn.get_active():
            return
        ok, msg = set_power_profile(profile)
        self.history_store.record(
            category="power",
            action="set_profile",
            target=profile,
            status="success" if ok else "failed",
            detail=msg,
        )
        self._set_banner(msg, role="info" if ok else "error")
        self.reload_async()

    def _render_polkit_and_advanced(self) -> None:
        self.actions_title.set_text(self._tr("Güç Eylemleri ve Polkit İzinleri", "Power Actions & Polkit Rules"))
        self.adv_title.set_text(
            self._tr("Gelişmiş Yapılandırma ve Geri Alma (Swap / GRUB / initramfs)", "Advanced Configuration & Rollback")
        )
        self.adv_desc.set_text(
            self._tr(
                "Swap, GRUB ve initramfs değişiklikleri asla otomatik uygulanmaz. Tüm değişiklikler öncesi otomatik yedek alınır ve geri alınabilir.",
                "Swap, GRUB, and initramfs changes are never auto-applied. Backups are created before every change for safe rollback.",
            )
        )
        pk = self.polkit_status
        if pk is None:
            self.polkit_label.set_text(self._tr("Polkit kuralı: Bilinmiyor", "Polkit rule: Unknown"))
            self.polkit_remove_btn.set_sensitive(False)
        elif pk.installed:
            self.polkit_label.set_text(self._tr(f"Polkit kuralı etkin: {pk.path}", f"Polkit rule active: {pk.path}"))
            self.polkit_remove_btn.set_sensitive(True)
        else:
            self.polkit_label.set_text(self._tr("Polkit kuralı kurulu değil (yalnızca aktif yerel yetkili kullanıcı).", "Polkit rule not installed (active local authorized user only)."))
            self.polkit_remove_btn.set_sensitive(False)

        backups = PowerBackupStore().list_backups()
        self.adv_plan_btn.set_sensitive(PRIVILEGED_GRUB_WRITE_ENABLED)
        self.adv_rollback_btn.set_sensitive(PRIVILEGED_GRUB_WRITE_ENABLED and bool(backups))
        if not PRIVILEGED_GRUB_WRITE_ENABLED:
            self.adv_desc.set_text(
                self._tr(
                    "Gelişmiş GRUB/initramfs yazma işlemleri bu release candidate sürümünde güvenlik denetimi nedeniyle devre dışı bırakılmıştır; salt okunur tanılama ve güç profilleri etkindir.",
                    "Privileged GRUB/initramfs writes are disabled in this release candidate pending root-owned backup storage; read-only diagnostics and power profiles remain active.",
                )
            )

    def _show_banner(self, text: str, role: str = "info") -> None:
        for child in list(self.banner_box.get_children()):
            self.banner_box.remove(child)
        self.banner_box.pack_start(inline_banner(text, role=role, language=self._lang()), False, False, 0)
        self.banner_box.show_all()

    def _record_history(self, action: str, target: str, ok: bool, detail: str = "") -> None:
        if self.history_store is not None:
            self.history_store.record(
                category="power",
                action=action,
                target=target,
                status="success" if ok else "error",
                detail=detail,
            )

    def _on_ext_install(self, _btn: Gtk.Button) -> None:
        ok, msg = install_extension()
        self._record_history("install_extension", HIBERNATE_EXT_UUID, ok, msg)
        self._show_banner(msg, role="success" if ok else "error")
        self.reload_async()

    def _on_ext_enable(self, _btn: Gtk.Button) -> None:
        ok, msg = enable_extension()
        self._record_history("enable_extension", HIBERNATE_EXT_UUID, ok, msg)
        self._show_banner(msg, role="success" if ok else "error")
        self.reload_async()

    def _on_ext_disable(self, _btn: Gtk.Button) -> None:
        ok, msg = disable_extension()
        self._record_history("disable_extension", HIBERNATE_EXT_UUID, ok, msg)
        self._show_banner(msg, role="info" if ok else "error")
        self.reload_async()

    def _on_ext_uninstall(self, _btn: Gtk.Button) -> None:
        ok, msg = uninstall_extension()
        self._record_history("uninstall_extension", HIBERNATE_EXT_UUID, ok, msg)
        self._show_banner(msg, role="info" if ok else "error")
        self.reload_async()

    def _confirm_power_action(self, action: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr(
                f"Sistem '{action}' durumuna geçirilsin mi?",
                f"Confirm triggering '{action}' now?",
            ),
        )
        dialog.get_style_context().add_class("kit-window")
        resp = dialog.run()
        dialog.destroy()
        if resp != Gtk.ResponseType.YES:
            return
        ok, msg = trigger_power_action(action)
        self._record_history(action, "logind", ok, msg)
        if not ok:
            self._show_banner(msg, role="error")

    def _on_configure_polkit(self, _btn: Gtk.Button) -> None:
        rule_text = build_polkit_rule()
        dialog = Gtk.Dialog(
            title=self._tr("Polkit İzin Kuralını Onayla", "Confirm Polkit Rule"),
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        apply_b = dialog.add_button(self._tr("Onayla ve Kur", "Approve & Install"), Gtk.ResponseType.OK)
        apply_b.get_style_context().add_class("suggested-action")
        dialog.set_default_size(560, 320)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.get_buffer().set_text(rule_text)
        box.pack_start(tv, True, True, 0)
        dialog.get_content_area().add(box)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            ok, msg = install_polkit_rule(rule_text)
            self._record_history("install_polkit", "hibernate-rule", ok, msg)
            self._show_banner(msg, role="success" if ok else "error")
            self.reload_async()
        dialog.destroy()

    def _on_remove_polkit(self, _btn: Gtk.Button) -> None:
        ok, msg = remove_polkit_rule()
        self._record_history("remove_polkit", "hibernate-rule", ok, msg)
        self._show_banner(msg, role="info" if ok else "error")
        self.reload_async()

    def _on_open_advanced_dialog(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=self._tr("Gelişmiş Swap / GRUB / initramfs Yapılandırması", "Advanced Swap / GRUB / initramfs Setup"),
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        apply_b = dialog.add_button(self._tr("Yedek Al ve GRUB/initramfs Uygula", "Backup & Apply GRUB/initramfs"), Gtk.ResponseType.OK)
        apply_b.get_style_context().add_class("suggested-action")
        dialog.set_default_size(560, 340)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)

        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        uuid_e = Gtk.Entry()
        uuid_e.set_placeholder_text("örn. 1234-ABCD-...")
        uuid_e.set_hexpand(True)
        offset_e = Gtk.Entry()
        offset_e.set_placeholder_text(self._tr("İsteğe bağlı (swapfile offset)", "Optional (swapfile offset)"))
        grid.attach(Gtk.Label(label="Resume UUID:", xalign=0), 0, 0, 1, 1)
        grid.attach(uuid_e, 1, 0, 1, 1)
        grid.attach(Gtk.Label(label="Resume Offset:", xalign=0), 0, 1, 1, 1)
        grid.attach(offset_e, 1, 1, 1, 1)
        box.pack_start(grid, False, False, 0)

        plan_tv = Gtk.TextView()
        plan_tv.set_editable(False)
        plan_tv.set_monospace(True)
        sample_cmds = "\n".join(" ".join(c) for c in build_swapfile_plan(8))
        sample_grub = plan_grub_resume_update('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"', "YOUR-SWAP-UUID")
        plan_tv.get_buffer().set_text(
            f"# Swapfile plan (8 GiB örnek):\n{sample_cmds}\n\n# GRUB önizleme:\n{sample_grub}"
        )
        box.pack_start(plan_tv, True, True, 0)
        dialog.get_content_area().add(box)
        dialog.show_all()

        if dialog.run() == Gtk.ResponseType.OK:
            u_txt = uuid_e.get_text().strip()
            off_txt = offset_e.get_text().strip()
            try:
                off_val = int(off_txt) if off_txt else None
                ok, msg = apply_grub_and_initramfs(u_txt, resume_offset=off_val)
            except Exception as exc:
                ok, msg = False, str(exc)
            self._record_history("apply_grub_initramfs", u_txt or "resume", ok, msg)
            self._show_banner(msg, role="success" if ok else "error")
            self.reload_async()
        dialog.destroy()

    def _on_rollback_backup(self, _btn: Gtk.Button) -> None:
        ok, msg = rollback_latest_backup()
        self._record_history("rollback_power_config", "grub_initramfs", ok, msg)
        self._show_banner(msg, role="success" if ok else "error")
        self.reload_async()
