"""System Maintenance & Health Center page controller (Section 9)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import inline_banner

from studio.core.history import ActionHistoryStore
from studio.maintenance.models import CleanupCandidate, HealthCheckItem
from studio.maintenance.service import (
    collect_health_checks,
    execute_cleanup,
    scan_cleanup_candidates,
)
from studio.ui.components import section_title, setting_row, settings_group, status_badge


def _fmt_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MiB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KiB"
    return f"{num_bytes} B"


class MaintenancePageController:
    """GTK3 controller for factual health checks and user-confirmed safe cleanup."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.checks: list[HealthCheckItem] = []
        self.candidates: list[CleanupCandidate] = []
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
        self.refresh_btn = Gtk.Button(label=self._tr("Taramayı Yenile", "Rescan"))
        self.refresh_btn.get_style_context().add_class("kit-secondary-action")
        self.refresh_btn.connect("clicked", lambda _b: self.reload_async())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Sistem Bakımı ve Sağlık Merkezi", "System Maintenance & Health Center"),
            self._tr(
                "Gerçek sistem sağlık kontrollerini inceleyin ve kullanıcı onaylı güvenli temizlik yapın.",
                "Inspect factual system health checks and perform user-confirmed safe cleanup.",
            ),
            actions=actions,
        )
        self.header.set_stack_actions_on_narrow()
        self.container.pack_start(self.header, False, False, 0)

        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_style_context().add_class("dim-label")
        self.container.pack_start(self.status, False, False, 0)
        self._update_status()

        self.disk_health_link = Gtk.Button(halign=Gtk.Align.START)
        self.disk_health_link.set_no_show_all(True)
        self.disk_health_link.connect("clicked", lambda _button: self.window._navigate_to("disk_health"))
        self.container.pack_start(self.disk_health_link, False, False, 0)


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
        self._update_status()

        def worker() -> None:
            checks = collect_health_checks()
            candidates = scan_cleanup_candidates()
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, checks, candidates)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, checks: list[HealthCheckItem], candidates: list[CleanupCandidate]) -> bool:
        if self._destroyed:
            return False
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.checks = checks
        self.candidates = candidates
        self._update_status()
        self._render()
        return False

    def _update_status(self) -> None:
        if self._busy:
            text = self._tr("Sistem denetleniyor…", "Checking system health…")
        elif not self._has_loaded:
            text = self._tr(
                "Henüz tarama yapılmadı. Gerçek durumları görmek için taramayı başlatın.",
                "No scan has run yet. Start a scan to see factual system status.",
            )
        else:
            text = self._tr(
                f"{len(self.checks)} sağlık denetimi · {len(self.candidates)} güvenli temizlik önerisi",
                f"{len(self.checks)} health checks · {len(self.candidates)} safe cleanup suggestions",
            )
        self.status.set_text(text)
        self.status.set_visible(bool(text))

    def _render(self) -> None:
        self._clear_box(self.content_box)

        # Keep the health summary factual: it is a count of collected checks,
        # never a synthetic score.
        counts = {"ok": 0, "warning": 0, "error": 0, "unchecked": 0}
        for check in self.checks:
            counts[check.status if check.status in counts else "unchecked"] += 1
        summary = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        summary.set_homogeneous(True)
        for key, tr_label, en_label, role in (
            ("ok", "Başarılı", "Passed", "success"),
            ("warning", "Dikkat", "Attention", "warning"),
            ("error", "Başarısız", "Failed", "danger"),
            ("unchecked", "Denetlenmedi", "Not checked", "muted"),
        ):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("ds-metric-card")
            # Keep the four factual counts compact enough for the 640px
            # layout; the surrounding box still expands them on wide views.
            card.set_size_request(110, -1)
            title = Gtk.Label(label=self._tr(tr_label, en_label), xalign=0)
            title.get_style_context().add_class("ds-card-title")
            value = Gtk.Label(label=str(counts[key]), xalign=0)
            value.get_style_context().add_class("ds-metric-value")
            value.get_style_context().add_class(f"ds-status-{role}")
            card.pack_start(title, False, False, 0)
            card.pack_start(value, False, False, 0)
            summary.pack_start(card, True, True, 0)
        self.content_box.pack_start(summary, False, False, 0)

        h_card = settings_group()
        self.content_box.pack_start(section_title(self._tr("Sistem Durumu", "System Health")), False, False, 0)

        role_map = {"ok": "success", "warning": "warning", "error": "error", "info": "info"}
        lbl_map = {
            "ok": self._tr("Sağlıklı", "Healthy"),
            "warning": self._tr("Uyarı", "Warning"),
            "error": self._tr("Hata", "Error"),
            "info": self._tr("Bilgi", "Info"),
        }
        for check in self.checks:
            title, description = self._health_check_text(check)
            badge = status_badge(lbl_map.get(check.status, check.status), role_map.get(check.status, "neutral"))
            h_card.pack_start(setting_row(title, badge, description), False, False, 0)
            if check.detail and check.usage_percent is None:
                details = Gtk.Expander(label=self._tr("Teknik ayrıntılar", "Technical details"))
                details.set_margin_start(12)
                details.set_margin_bottom(8)
                details.add(Gtk.Label(label=check.detail, xalign=0, wrap=True, selectable=True))
                h_card.pack_start(details, False, False, 0)
        self.content_box.pack_start(h_card, False, False, 0)

        self.content_box.pack_start(section_title(self._tr("Güvenli Temizlik", "Safe Cleanup")), False, False, 0)
        cleanup = settings_group()
        if not self.candidates:
            notice = Gtk.Label(label=self._tr("Temizlenecek öğe yok.", "Nothing to clean."), xalign=0)
            notice.set_margin_top(12)
            notice.set_margin_bottom(12)
            notice.set_margin_start(12)
            cleanup.pack_start(notice, False, False, 0)
        for candidate in self.candidates:
            count = candidate.file_count
            size = _fmt_bytes(candidate.estimated_bytes)
            description = self._tr(f"{count} dosya · {size}", f"{count} files · {size}")
            clean_button = Gtk.Button(label=self._tr("Önizle ve Temizle", "Preview & Clean"))
            clean_button.connect("clicked", lambda _button, item=candidate: self._confirm_and_clean(item))
            cleanup.pack_start(setting_row(self._cleanup_title(candidate), clean_button, description), False, False, 0)
        self.content_box.pack_start(cleanup, False, False, 0)
        self.content_box.show_all()

    def _health_check_text(self, check: HealthCheckItem) -> tuple[str, str]:
        tr = self._tr
        if check.check_id == "disk_root":
            title = tr("Sistem diski", "System disk")
            if check.usage_percent is None:
                return title, tr("Disk kullanımı okunamadı.", "Could not read disk usage.")
            free = _fmt_bytes(check.free_bytes or 0)
            used = check.usage_percent
            return title, tr(f"%{used:.1f} dolu · {free} boş", f"{used:.1f}% used · {free} free")
        if check.check_id == "gsettings":
            return "GSettings", tr("Kullanılabilir.", "Available.") if check.status == "ok" else tr("Kullanılamıyor.", "Unavailable.")
        if check.check_id == "systemd":
            return "systemd", tr("Kullanıcı oturumu etkin.", "User session is active.") if check.status == "ok" else tr(
                "Kullanıcı oturumu algılanmadı.", "No user session detected.",
            )
        return check.check_id, ""

    def _cleanup_title(self, candidate: CleanupCandidate) -> str:
        titles = {
            "studio_cache": ("Desktop Studio geçici önbelleği", "Desktop Studio temporary cache"),
            "stale_rollbacks": ("Eski profil geri dönüş noktaları", "Old profile rollback points"),
            "user_thumbnails": ("Kullanıcı küçük resim önbelleği", "User thumbnail cache"),
        }
        return self._tr(*titles.get(candidate.candidate_id, (candidate.title, candidate.title)))

    def _confirm_and_clean(self, cand: CleanupCandidate) -> None:
        preview_files = "\n".join(cand.paths[:10])
        if len(cand.paths) > 10:
            extra = len(cand.paths) - 10
            preview_files += self._tr(f"\n… (+{extra} dosya)", f"\n… (+{extra} files)")
        dlg = Gtk.MessageDialog(
            transient_for=self.window,
            flags=0,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text=self._tr("Temizlik Onayı", "Confirm Cleanup"),
        )
        dlg.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        confirm = dlg.add_button(self._tr("Temizle", "Clean"), Gtk.ResponseType.OK)
        confirm.get_style_context().add_class("destructive-action")
        dlg.set_default_response(Gtk.ResponseType.CANCEL)
        title = self._cleanup_title(cand)
        dlg.format_secondary_text(
            self._tr(
                f"{title}\nTahmini kazanım: {_fmt_bytes(cand.estimated_bytes)}\n\nSilinecek dosyalar:\n{preview_files}",
                f"{title}\nEstimated space: {_fmt_bytes(cand.estimated_bytes)}\n\nFiles to delete:\n{preview_files}",
            )
        )
        resp = dlg.run()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK:
            return
        res = execute_cleanup(cand, confirmed=True)
        self.history_store.record(
            category="maintenance",
            action="cleanup",
            target=cand.candidate_id,
            status="success" if not res.errors else "partial",
            detail=f"deleted={res.deleted_files}, freed={_fmt_bytes(res.freed_bytes)}",
        )
        self._show_banner(
            self._tr(
                f"{res.deleted_files} dosya silindi ({_fmt_bytes(res.freed_bytes)}).",
                f"Deleted {res.deleted_files} files ({_fmt_bytes(res.freed_bytes)}).",
            ),
            "info" if not res.errors else "warning",
        )
        self.reload_async()

    def refresh_disk_health(self) -> None:
        controller = getattr(self.window, "disk_health_page", None)
        if controller is None:
            return
        warnings = controller.warning_count()
        if warnings:
            label = self._tr(f"Disk sağlığı · {warnings} uyarılı disk", f"Disk health · {warnings} drives with alerts")
        else:
            label = self._tr("Fiziksel disk sağlığını görüntüle", "View physical disk health")
        self.disk_health_link.set_label(label)
        self.disk_health_link.set_visible(True)

    def refresh_texts(self) -> None:
        self.refresh_btn.set_label(self._tr("Taramayı Yenile", "Rescan"))
        self.header.set_texts(
            self._tr("Sistem Bakımı ve Sağlık Merkezi", "System Maintenance & Health Center"),
            self._tr(
                "Gerçek sistem sağlık kontrollerini inceleyin ve kullanıcı onaylı güvenli temizlik yapın.",
                "Inspect factual system health checks and perform user-confirmed safe cleanup.",
            ),
        )
        self._update_status()
        if self._has_loaded:
            self._render()
