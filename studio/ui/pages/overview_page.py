"""Redesigned Overview page (Faz 6.2)."""

from __future__ import annotations

import os
import shutil
import subprocess
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from zorin_ui.gtk3 import inline_banner, page_header, resolve_symbolic_icon

from studio.core.app_inventory import detect_distro_info, find_sourcedock_command, open_sourcedock_updates
from studio.ui.components import metric_card, responsive_flowbox, status_badge


def _detect_gnome_version() -> str:
    if not shutil.which("gnome-shell"):
        return ""
    try:
        res = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=3, check=False)
        if res.returncode == 0:
            parts = res.stdout.strip().split()
            if len(parts) >= 3:
                return parts[2]
    except Exception:
        pass
    return ""


class OverviewPageController:
    """Manages the redesigned Overview dashboard page."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self._gnome_ver = _detect_gnome_version()
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        self.header = page_header(
            self._tr("Genel Bakış", "Overview"),
            self._tr(
                "Masaüstü ortamı, uygulama envanteri, servis sağlığı ve profillere hızlı erişim.",
                "Quick overview of your desktop environment, app inventory, services, and profiles.",
            ),
        )
        self.container.pack_start(self.header, False, False, 0)

        self.warning_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.warning_box, False, False, 0)

        # 1. Metric cards as first visible content section
        self.metrics_flow = responsive_flowbox(spacing=10, max_per_line=3)
        self.metrics_flow.set_homogeneous(True)
        self.container.pack_start(self.metrics_flow, False, False, 0)

        # 2. Compact System Info + SourceDock Integration cards
        top_flow = responsive_flowbox(spacing=12, max_per_line=2)
        top_flow.set_homogeneous(True)
        self.container.pack_start(top_flow, False, False, 0)

        self.sys_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.sys_card.get_style_context().add_class("kit-card")
        self.sys_title = Gtk.Label(xalign=0)
        self.sys_title.get_style_context().add_class("kit-section-title")
        self.sys_card.pack_start(self.sys_title, False, False, 0)
        self.sys_grid = Gtk.Grid(column_spacing=18, row_spacing=4)
        self.sys_card.pack_start(self.sys_grid, False, False, 0)
        top_flow.add(self.sys_card)

        self.sd_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.sd_card.get_style_context().add_class("kit-card")
        self.sd_title = Gtk.Label(xalign=0)
        self.sd_title.get_style_context().add_class("kit-section-title")
        self.sd_card.pack_start(self.sd_title, False, False, 0)
        self.sd_desc = Gtk.Label(xalign=0)
        self.sd_desc.set_line_wrap(True)
        self.sd_desc.get_style_context().add_class("dim-label")
        self.sd_card.pack_start(self.sd_desc, False, False, 0)
        self.sd_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.sd_actions.set_margin_top(2)
        self.sd_open_btn = Gtk.Button(label="SourceDock")
        self.sd_open_btn.connect("clicked", lambda _b: self._launch_sourcedock())
        self.sd_updates_btn = Gtk.Button(label=self._tr("Güncellemeler", "Updates"))
        self.sd_updates_btn.connect("clicked", lambda _b: open_sourcedock_updates())
        self.sd_actions.pack_start(self.sd_open_btn, False, False, 0)
        self.sd_actions.pack_start(self.sd_updates_btn, False, False, 0)
        self.sd_card.pack_start(self.sd_actions, False, False, 0)
        top_flow.add(self.sd_card)

        # Bottom cards: Quick Actions + Recent Actions
        bottom_flow = responsive_flowbox(spacing=12, max_per_line=2)
        bottom_flow.set_homogeneous(True)
        self.container.pack_start(bottom_flow, False, False, 0)

        self.quick_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.quick_card.get_style_context().add_class("kit-card")
        self.quick_title = Gtk.Label(xalign=0)
        self.quick_title.get_style_context().add_class("kit-section-title")
        self.quick_card.pack_start(self.quick_title, False, False, 0)
        self.quick_flow = responsive_flowbox(spacing=8, max_per_line=3)
        self.quick_card.pack_start(self.quick_flow, False, False, 0)
        bottom_flow.add(self.quick_card)

        self.recent_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.recent_card.get_style_context().add_class("kit-card")
        self.recent_title = Gtk.Label(xalign=0)
        self.recent_title.get_style_context().add_class("kit-section-title")
        self.recent_card.pack_start(self.recent_title, False, False, 0)
        self.recent_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.recent_card.pack_start(self.recent_list, False, False, 0)
        bottom_flow.add(self.recent_card)

    def _launch_sourcedock(self) -> None:
        cmd = find_sourcedock_command()
        if cmd:
            subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def refresh(self) -> None:
        lang = self._lang()
        self.header.set_texts(
            self._tr("Genel Bakış", "Overview"),
            self._tr(
                "Masaüstü ortamı, uygulama envanteri, servis sağlığı ve profillere hızlı erişim.",
                "Quick overview of your desktop environment, app inventory, services, and profiles.",
            ),
        )

        for child in self.warning_box.get_children():
            self.warning_box.remove(child)
        if self.window.backend is None:
            self.warning_box.pack_start(
                inline_banner(
                    self._tr(
                        "Masaüstü ikon uzantısı bulunamadı; İkon Ayarları dışındaki tüm modüller etkin.",
                        "Desktop icon extension not found; all other modules remain active.",
                    ),
                    role="info",
                    language=lang,
                ),
                False,
                False,
                0,
            )
            self.warning_box.show_all()

        # System Info Grid
        self.sys_title.set_text(self._tr("Sistem Bilgileri", "System Information"))
        for child in self.sys_grid.get_children():
            self.sys_grid.remove(child)
        distro_id, _ = detect_distro_info()
        de = os.environ.get("XDG_CURRENT_DESKTOP", self._tr("Bilinmiyor", "Unknown"))
        sess = os.environ.get("XDG_SESSION_TYPE", self._tr("Bilinmiyor", "Unknown")).upper()
        gnome_v = self._gnome_ver or self._tr("Bilinmiyor", "Unknown")
        rows = (
            (self._tr("İşletim Sistemi", "OS"), distro_id.title(), 0, 0),
            (self._tr("Masaüstü", "Desktop"), de, 0, 2),
            (self._tr("GNOME Sürümü", "GNOME"), gnome_v, 1, 0),
            (self._tr("Oturum", "Session"), sess, 1, 2),
        )
        for k, v, r, c in rows:
            kl = Gtk.Label(label=f"{k}:", xalign=0)
            kl.get_style_context().add_class("dim-label")
            vl = Gtk.Label(label=v, xalign=0)
            vl.set_ellipsize(Pango.EllipsizeMode.END)
            self.sys_grid.attach(kl, c, r, 1, 1)
            self.sys_grid.attach(vl, c + 1, r, 1, 1)
        self.sys_grid.show_all()

        # SourceDock Card
        self.sd_title.set_text(self._tr("SourceDock Entegrasyonu", "SourceDock Integration"))
        sd_cmd = find_sourcedock_command()
        if sd_cmd:
            self.sd_desc.set_text(
                self._tr(
                    "Kurulu — Paket yönetimi, güncellemeler ve uygulama ayrıntıları SourceDock üzerinden yürütülür.",
                    "Installed — Package management, updates, and app details are handled by SourceDock.",
                )
            )
            self.sd_open_btn.set_sensitive(True)
            self.sd_updates_btn.set_sensitive(True)
        else:
            self.sd_desc.set_text(
                self._tr(
                    "Kurulu değil — Desktop Studio salt okunur envanter ve profil yedekleriyle bağımsız çalışır.",
                    "Not installed — Desktop Studio runs standalone with read-only inventory and profile backups.",
                )
            )
            self.sd_open_btn.set_sensitive(False)
            self.sd_updates_btn.set_sensitive(False)
        self.sd_updates_btn.set_label(self._tr("Güncellemeler", "Updates"))

        # Metric Cards
        for child in self.metrics_flow.get_children():
            self.metrics_flow.remove(child)

        apps_val = "…" if self.window.applications_loading else str(len(self.window.applications))
        startup_entries = getattr(self.window.startup_page, "entries", [])
        startup_val = str(sum(1 for e in startup_entries if e.enabled)) if startup_entries else "…"
        units = getattr(self.window.services_page, "user_units", [])
        if getattr(self.window.services_page, "_loading", False):
            svc_run_val = svc_fail_val = "…"
        elif units:
            svc_run_val = str(sum(1 for u in units if u.active_state == "active"))
            svc_fail_val = str(sum(1 for u in units if u.active_state == "failed" or u.sub_state == "failed"))
        else:
            svc_run_val = svc_fail_val = "—"
        layouts_val = str(len(self.window.layout_store.load_all()))
        profiles_val = str(len(self.window.profiles_page.profiles)) if hasattr(self.window, "profiles_page") else "0"

        cards = (
            (self._tr("Kurulu Uygulamalar", "Installed Apps"), apps_val, "view-app-grid-symbolic", "applications"),
            (self._tr("Etkin Başlangıç", "Active Startup"), startup_val, "system-run-symbolic", "startup"),
            (self._tr("Çalışan Servisler", "Running Services"), svc_run_val, "media-playback-start-symbolic", "services"),
            (self._tr("Başarısız Servisler", "Failed Services"), svc_fail_val, "dialog-error-symbolic", "services"),
            (self._tr("Kayıtlı Düzenler", "Saved Layouts"), layouts_val, "view-paged-symbolic", "layouts"),
            (self._tr("Kayıtlı Profiller", "Saved Profiles"), profiles_val, "user-bookmarks-symbolic", "profiles"),
        )
        for title, val, icon_n, target in cards:
            self.metrics_flow.add(
                metric_card(title, val, icon_name=icon_n, on_click=lambda t_k=target: self.window._navigate_to(t_k))
            )
        self.metrics_flow.show_all()

        # Quick Actions
        self.quick_title.set_text(self._tr("Hızlı İşlemler", "Quick Actions"))
        for child in self.quick_flow.get_children():
            self.quick_flow.remove(child)
        for tr_l, en_l, target in (
            ("Yeni Profil", "New Profile", "profiles"),
            ("Sistem Bilgileri", "System Info", "system_information"),
            ("GNOME Eklentileri", "GNOME Extensions", "extensions"),
            ("Uygulama İzinleri", "App Permissions", "permissions"),
            ("Sistem Bakımı", "Maintenance", "maintenance"),
            ("Tanılama", "Diagnostics", "diagnostics"),
        ):
            b = Gtk.Button(label=self._tr(tr_l, en_l))
            b.connect("clicked", lambda _b, tk=target: self.window._navigate_to(tk))
            self.quick_flow.add(b)
        self.quick_flow.show_all()

        # Recent Actions
        self.recent_title.set_text(self._tr("Son İşlemler", "Recent Actions"))
        for child in self.recent_list.get_children():
            self.recent_list.remove(child)
        recent = self.window.history_store.load()[:4]
        if not recent:
            lbl = Gtk.Label(label=self._tr("Henüz kayıtlı işlem yok.", "No recorded actions yet."), xalign=0)
            lbl.get_style_context().add_class("dim-label")
            self.recent_list.pack_start(lbl, False, False, 0)
        else:
            for item in recent:
                row_lbl = Gtk.Label(label=f"• {item.timestamp} — {item.target} ({item.status})", xalign=0)
                row_lbl.set_ellipsize(Pango.EllipsizeMode.END)
                self.recent_list.pack_start(row_lbl, False, False, 0)
        self.recent_list.show_all()
