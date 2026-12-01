"""System Maintenance & Health Center page controller (Section 9)."""

from __future__ import annotations

import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # type: ignore

from zorin_ui.gtk3 import empty_state, inline_banner, page_header

from studio.core.history import ActionHistoryStore
from studio.maintenance.models import CleanupCandidate, HealthCheckItem
from studio.maintenance.service import (
    collect_health_checks,
    execute_cleanup,
    scan_cleanup_candidates,
)
from studio.ui.components import status_badge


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

        self.header = page_header(
            self._tr("Sistem Bakımı ve Sağlık Merkezi", "System Maintenance & Health Center"),
            self._tr(
                "Gerçek sistem sağlık kontrollerini inceleyin ve kullanıcı onaylı güvenli temizlik yapın.",
                "Inspect factual system health checks and perform user-confirmed safe cleanup.",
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
            checks = collect_health_checks()
            candidates = scan_cleanup_candidates()
            if not self._destroyed:
                GLib.idle_add(self._on_loaded, checks, candidates)

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, checks: list[HealthCheckItem], candidates: list[CleanupCandidate]) -> bool:
        self._busy = False
        self._has_loaded = True
        self.refresh_btn.set_sensitive(True)
        self.checks = checks
        self.candidates = candidates
        self._render()
        return False

    def _render(self) -> None:
        self._clear_box(self.content_box)

        # Health checks card
        h_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        h_card.get_style_context().add_class("kit-card")
        h_title = Gtk.Label(label=self._tr("Sistem Sağlık Kontrolleri", "System Health Checks"), xalign=0)
        h_title.get_style_context().add_class("kit-card-title")
        h_card.pack_start(h_title, False, False, 0)

        role_map = {"ok": "success", "warning": "warning", "error": "error", "info": "info"}
        lbl_map = {
            "ok": self._tr("Sağlıklı", "Healthy"),
            "warning": self._tr("Uyarı", "Warning"),
            "error": self._tr("Hata", "Error"),
            "info": self._tr("Bilgi", "Info"),
        }
        for chk in self.checks:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.pack_start(status_badge(lbl_map.get(chk.status, chk.status), role_map.get(chk.status, "neutral")), False, False, 0)
            txt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            txt_box.pack_start(Gtk.Label(label=chk.summary, xalign=0), False, False, 0)
            if chk.detail:
                dlbl = Gtk.Label(label=chk.detail, xalign=0)
                dlbl.get_style_context().add_class("kit-caption")
                txt_box.pack_start(dlbl, False, False, 0)
            row.pack_start(txt_box, True, True, 0)
            h_card.pack_start(row, False, False, 0)
        self.content_box.pack_start(h_card, False, False, 0)

        # Safe cleanup candidates
        c_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c_card.get_style_context().add_class("kit-card")
        c_title = Gtk.Label(label=self._tr("Güvenli Bakım Adayları", "Safe Cleanup Candidates"), xalign=0)
        c_title.get_style_context().add_class("kit-card-title")
        c_card.pack_start(c_title, False, False, 0)

        if not self.candidates:
            c_card.pack_start(
                empty_state(
                    self._tr("Temizlenecek Öğe Yok", "Nothing to Clean"),
                    self._tr(
                        "Desktop Studio önbelleği ve eski yedekler temiz görünüyor.",
                        "Desktop Studio caches and stale backups look clean.",
                    ),
                    icon_name="emblem-ok-symbolic",
                ),
                False,
                False,
                0,
            )
        else:
            for cand in self.candidates:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                t_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                t_row.pack_start(Gtk.Label(label=cand.title, xalign=0), False, False, 0)
                t_row.pack_start(
                    status_badge(
                        cand.risk_level.upper(),
                        "info" if cand.risk_level == "low" else "warning",
                    ),
                    False,
                    False,
                    0,
                )
                info.pack_start(t_row, False, False, 0)
                sub = Gtk.Label(
                    label=f"{cand.owner_app} • {cand.file_count} {self._tr('dosya', 'files')} • {_fmt_bytes(cand.estimated_bytes)}",
                    xalign=0,
                )
                sub.get_style_context().add_class("kit-caption")
                info.pack_start(sub, False, False, 0)
                row.pack_start(info, True, True, 0)

                clean_btn = Gtk.Button(label=self._tr("Önizle ve Temizle", "Preview & Clean"))
                clean_btn.get_style_context().add_class("destructive-action")
                clean_btn.connect("clicked", lambda _b, c=cand: self._confirm_and_clean(c))
                row.pack_end(clean_btn, False, False, 0)
                c_card.pack_start(row, False, False, 0)

        self.content_box.pack_start(c_card, False, False, 0)
        self.content_box.show_all()

    def _confirm_and_clean(self, cand: CleanupCandidate) -> None:
        preview_files = "\n".join(cand.paths[:10])
        if len(cand.paths) > 10:
            preview_files += f"\n... (+{len(cand.paths) - 10} more)"
        dlg = Gtk.MessageDialog(
            transient_for=self.window,
            flags=0,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK_CANCEL,
            text=self._tr("Temizlik Onayı", "Confirm Cleanup"),
        )
        dlg.format_secondary_text(
            self._tr(
                f"{cand.title}\nTahmini kazanım: {_fmt_bytes(cand.estimated_bytes)}\n\nSilinecek dosyalar:\n{preview_files}",
                f"{cand.title}\nEstimated space: {_fmt_bytes(cand.estimated_bytes)}\n\nFiles to delete:\n{preview_files}",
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

    def refresh_texts(self) -> None:
        self.refresh_btn.set_label(self._tr("Taramayı Yenile", "Rescan"))
        self.header.set_texts(
            self._tr("Sistem Bakımı ve Sağlık Merkezi", "System Maintenance & Health Center"),
            self._tr(
                "Gerçek sistem sağlık kontrollerini inceleyin ve kullanıcı onaylı güvenli temizlik yapın.",
                "Inspect factual system health checks and perform user-confirmed safe cleanup.",
            ),
        )
        if self._has_loaded:
            self._render()
