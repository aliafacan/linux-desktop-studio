"""Redesigned Action History page (Faz 6.3)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

import json
from pathlib import Path
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango

from zorin_ui.gtk3 import empty_state

from studio.core.atomic_io import atomic_write_text
from studio.core.history import ActionHistoryStore, HistoryEntry
from studio.core.redaction import redact_sensitive_text
from studio.ui.components import responsive_flowbox, status_badge
from i18n import t, translate_status



_CATEGORY_LABEL_KEYS = {
    "all": "history_category_all", "autostart": "history_category_autostart",
    "services": "history_category_services", "profiles": "history_category_profiles",
    "desktop": "history_category_desktop", "desktop_settings": "nav_desktop_settings",
    "permissions": "tab_permissions", "extensions": "nav_extensions",
    "disk_health": "disk_health_title", "power": "nav_power", "maintenance": "tab_health", "inventory": "tab_installed",
}

_ACTION_LABELS = {
    "health_alert": ("Disk Sağlığı Uyarısı", "Drive Health Alert"),
    "disk_self_test": ("Disk Öz Testi", "Drive Self-test"),
    "apply": ("Profil Uygula", "Apply Profile"), "enable": ("Etkinleştir", "Enable"),
    "disable": ("Devre Dışı Bırak", "Disable"), "create": ("Oluştur", "Create"),
    "update": ("Güncelle", "Update"), "remove": ("Kaldır", "Remove"),
    "export": ("Dışa Aktar", "Export"), "start": ("Başlat", "Start"),
    "stop": ("Durdur", "Stop"), "restart": ("Yeniden Başlat", "Restart"),
    "test_launch": ("Test Çalıştır", "Test Launch"), "set": ("Ayarı Değiştir", "Change Setting"),
    "reset": ("Varsayılanları Geri Yükle", "Restore Defaults"), "cleanup": ("Temizle", "Clean"),
    "override": ("İzni Değiştir", "Change Permission"), "install": ("Kur", "Install"),
    "uninstall": ("Kaldır", "Uninstall"), "set_profile": ("Güç Profilini Değiştir", "Change Power Profile"),
    "hibernate": ("Hazırda Beklet", "Hibernate"), "hybrid-sleep": ("Hibrit Uyku", "Hybrid Sleep"),
    "suspend-then-hibernate": ("Uykudan Hazırda Beklet", "Suspend Then Hibernate"),
}


def history_action_label(language: str, action: str) -> str:
    turkish, english = _ACTION_LABELS.get(action, ("İşlem", "Action"))
    return turkish if language == "tr" else english


def format_history_detail(detail: str, lang: str = "tr") -> str:
    """Translate technical ok=/failed=/rolled_back=/skipped= tokens into readable text."""
    if not detail:
        return ""
    return (detail.replace("ok=", t(lang, "history_detail_success"))
            .replace("failed=", t(lang, "history_detail_failed"))
            .replace("rolled_back=", t(lang, "history_detail_rolled_back"))
            .replace("skipped=", t(lang, "history_detail_skipped"))
            .replace("Permission denied", t(lang, "history_permission_denied")))


class HistoryPageController:
    """Displays redacted startup, service, profile, and desktop action history."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.entries: list[HistoryEntry] = []
        self.status_filter = "all"
        self.category_filter = "all"
        self.search_text = ""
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
        self.refresh_btn.connect("clicked", lambda _b: self.reload())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.more_btn = Gtk.Button()
        self.more_btn.get_style_context().add_class("icon-button")
        self.more_btn.set_tooltip_text(self._tr("Geçmiş işlemleri", "History actions"))
        self.more_btn.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.MENU))
        self.more_btn.connect("clicked", self._on_more_menu)
        actions.pack_start(self.more_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("İşlem Geçmişi", "Action History"),
            self._tr(
                "Başlangıç, servis, profil ve masaüstü işlemlerinin maskelenmiş kaydı.",
                "Redacted record of startup, service, profile, and desktop operations.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        toolbar.get_style_context().add_class("ds-surface")
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Hedef veya işlem ara...", "Search target or action..."))
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        top_bar.pack_start(self.search_entry, True, True, 0)

        self.cat_combo = Gtk.ComboBoxText()
        self._populate_categories()
        self.cat_combo.set_active_id("all")
        self.cat_combo.connect("changed", self._on_cat_changed)
        top_bar.pack_end(self.cat_combo, False, False, 0)
        toolbar.pack_start(top_bar, False, False, 0)

        chip_flow = responsive_flowbox(spacing=6, max_per_line=7)
        self.status_buttons: dict[str, Gtk.ToggleButton] = {}
        for key, tr_l, en_l in (
            ("all", "Tümü", "All"),
            ("success", "Başarılı", "Success"),
            ("error", "Başarısız", "Failed"),
            ("partial", "Kısmi", "Partial"),
            ("rolled_back", "Geri Alındı", "Rolled Back"),
            ("skipped", "Atlandı", "Skipped"),
        ):
            btn = Gtk.ToggleButton(label=self._tr(tr_l, en_l))
            btn.get_style_context().add_class("filter-chip")
            if key == "all":
                btn.set_active(True)
            btn.connect("toggled", self._on_status_toggled, key)
            chip_flow.add(btn)
            self.status_buttons[key] = btn
        toolbar.pack_start(chip_flow, False, False, 0)
        self.container.pack_start(toolbar, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_vexpand(True)
        self.container.pack_start(self.stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(260)
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        scroller.add(self.listbox)
        self.stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self.empty_holder, "empty")

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("İşlem Geçmişi", "Action History"),
            self._tr(
                "Başlangıç, servis, profil ve masaüstü işlemlerinin maskelenmiş kaydı.",
                "Redacted record of startup, service, profile, and desktop operations.",
            ),
        )
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Hedef veya işlem ara...", "Search target or action..."))
        self.cat_combo.handler_block_by_func(self._on_cat_changed)
        self._populate_categories()
        self.cat_combo.handler_unblock_by_func(self._on_cat_changed)
        self.more_btn.set_tooltip_text(self._tr("Geçmiş işlemleri", "History actions"))
        self.more_btn.get_accessible().set_name(self.more_btn.get_tooltip_text())
        labels = {
            "all": ("Tümü", "All"),
            "success": ("Başarılı", "Success"),
            "error": ("Başarısız", "Failed"),
            "partial": ("Kısmi", "Partial"),
            "rolled_back": ("Geri Alındı", "Rolled Back"),
            "skipped": ("Atlandı", "Skipped"),
        }
        for k, btn in self.status_buttons.items():
            tr_l, en_l = labels[k]
            btn.set_label(self._tr(tr_l, en_l))
        self.reload()

    def _populate_categories(self) -> None:
        """Refresh category labels in place while preserving the selected key."""
        active = self.category_filter
        self.cat_combo.remove_all()
        for key, label in _CATEGORY_LABEL_KEYS.items():
            self.cat_combo.append(key, t(self._lang(), label))
        self.cat_combo.set_active_id(active)

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().casefold()
        self._render_list()

    def _on_cat_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.category_filter = combo.get_active_id() or "all"
        self._render_list()

    def _on_status_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if not button.get_active():
            if self.status_filter == key:
                button.set_active(True)
            return
        self.status_filter = key
        for k, b in self.status_buttons.items():
            if k != key and b.get_active():
                b.set_active(False)
        self._render_list()

    def _normalized_status(self, status: str) -> str:
        s = (status or "").strip().lower()
        if s in {"ok", "success"}:
            return "success"
        if s in {"failed", "error"}:
            return "error"
        if s in {"partial", "partial_success"}:
            return "partial"
        if s in {"rolled_back", "rollback"}:
            return "rolled_back"
        if s == "skipped":
            return "skipped"
        return s

    def _category_icon(self, category: str) -> str:
        c = (category or "").lower()
        if c == "autostart":
            return "system-run-symbolic"
        if c == "services":
            return "preferences-system-symbolic"
        if c == "profiles":
            return "user-bookmarks-symbolic"
        return "view-paged-symbolic"

    def reload(self) -> None:
        self.entries = self.history_store.load()
        self._render_list()

    def _render_list(self) -> None:
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)

        filtered: list[HistoryEntry] = []
        for entry in self.entries:
            norm_st = self._normalized_status(entry.status)
            if self.status_filter != "all" and norm_st != self.status_filter:
                continue
            if self.category_filter != "all" and entry.category != self.category_filter:
                continue
            if self.search_text:
                hay = f"{entry.action} {entry.target} {entry.detail} {entry.category}".casefold()
                if self.search_text not in hay:
                    continue
            filtered.append(entry)

        if not filtered:
            for child in list(self.empty_holder.get_children()):
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("İşlem kaydı bulunamadı", "No action history found"),
                    self._tr(
                        "Arama/filtre ölçütlerini değiştirin veya yeni işlemler gerçekleştirin.",
                        "Adjust filters or perform startup/service/profile actions.",
                    ),
                    icon_name="document-open-recent-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.stack.set_visible_child_name("empty")
            return

        status_meta = {
            "success": (t(self._lang(), "status_success"), "success"),
            "error": (t(self._lang(), "status_failed"), "danger"),
            "partial": (t(self._lang(), "status_partial"), "warning"),
            "rolled_back": (t(self._lang(), "status_rolled_back"), "info"),
            "skipped": (t(self._lang(), "status_skipped"), "neutral"),
        }
        last_date = ""
        for entry in filtered:
            date_part = entry.timestamp.split(" ")[0] if entry.timestamp else ""
            if date_part and date_part != last_date:
                last_date = date_part
                hdr_row = Gtk.ListBoxRow()
                hdr_row.set_selectable(False)
                hdr_row.set_activatable(False)
                hdr_lbl = Gtk.Label(label=date_part, xalign=0)
                hdr_lbl.get_style_context().add_class("kit-caption")
                hdr_lbl.get_style_context().add_class("dim-label")
                hdr_lbl.set_margin_top(6)
                hdr_lbl.set_margin_bottom(2)
                hdr_lbl.set_margin_start(10)
                hdr_row.add(hdr_lbl)
                self.listbox.add(hdr_row)

            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            hbox.set_margin_top(8)
            hbox.set_margin_bottom(8)
            hbox.set_margin_start(10)
            hbox.set_margin_end(10)

            hbox.pack_start(
                Gtk.Image.new_from_icon_name(self._category_icon(entry.category), Gtk.IconSize.LARGE_TOOLBAR),
                False,
                False,
                0,
            )

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            act_label = history_action_label(self._lang(), entry.action)
            title_lbl = Gtk.Label(label=f"{act_label} — {entry.target}", xalign=0)
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            col.pack_start(title_lbl, False, False, 0)

            category = t(self._lang(), _CATEGORY_LABEL_KEYS.get(entry.category, "status_unknown"))
            sub_lbl = Gtk.Label(label=f"{entry.timestamp} · {category}", xalign=0)
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub_lbl.get_style_context().add_class("dim-label")
            col.pack_start(sub_lbl, False, False, 0)
            hbox.pack_start(col, True, True, 0)

            norm_st = self._normalized_status(entry.status)
            st_label, st_role = status_meta.get(norm_st, (t(self._lang(), "status_unknown"), "neutral"))
            hbox.pack_end(status_badge(st_label, role=st_role), False, False, 0)

            det_btn = Gtk.Button(label=self._tr("Ayrıntılar", "Details"))
            det_btn.get_style_context().add_class("flat")
            det_btn.connect("clicked", lambda _b, e=entry: self._show_entry_dialog(e))
            hbox.pack_end(det_btn, False, False, 0)

            row.add(hbox)
            self.listbox.add(row)

        self.listbox.show_all()
        self.stack.set_visible_child_name("list")

    def _show_entry_dialog(self, entry: HistoryEntry) -> None:
        dialog = Gtk.Dialog(
            title=self._tr("İşlem Ayrıntıları", "Action Details"),
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        dialog.set_default_size(460, 260)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)
        language = self._lang()
        category = t(language, _CATEGORY_LABEL_KEYS.get(entry.category, "status_unknown"))
        action = history_action_label(language, entry.action)
        status = translate_status(language, entry.status)
        det = format_history_detail(entry.detail, language) or "—"
        lbl = Gtk.Label(
            label=(
                f"{self._tr('Tarih / Saat', 'Timestamp')}: {entry.timestamp}\n"
                f"{self._tr('Kategori', 'Category')}: {category}\n"
                f"{self._tr('İşlem', 'Action')}: {action}\n"
                f"{self._tr('Hedef', 'Target')}: {entry.target}\n"
                f"{self._tr('Durum', 'Status')}: {status}\n"
                f"{self._tr('Ayrıntı', 'Detail')}: {det}"
            ),
            xalign=0,
        )
        lbl.set_line_wrap(True)
        lbl.set_selectable(True)
        box.pack_start(lbl, True, True, 0)
        dialog.get_content_area().add(box)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _on_more_menu(self, btn: Gtk.Button) -> None:
        menu = Gtk.Menu()
        mi_exp = Gtk.MenuItem(label=self._tr("Geçmişi Dışa Aktar (JSON)", "Export History (JSON)"))
        mi_exp.connect("activate", self._on_export)
        mi_clr = Gtk.MenuItem(label=self._tr("Geçmişi Temizle", "Clear History"))
        mi_clr.connect("activate", self._on_clear)
        menu.append(mi_exp)
        menu.append(mi_clr)
        menu.show_all()
        menu.popup_at_widget(btn, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)

    def _on_export(self, _item: Gtk.MenuItem) -> None:
        dialog = Gtk.FileChooserDialog(
            title=self._tr("İşlem Geçmişini Dışa Aktar", "Export Action History"),
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        dialog.set_current_name("zorin-studio-history.json")
        if dialog.run() == Gtk.ResponseType.OK:
            target = dialog.get_filename()
            if target:
                payload = json.dumps(
                    [
                        {
                            "timestamp": e.timestamp,
                            "category": e.category,
                            "action": e.action,
                            "target": redact_sensitive_text(e.target),
                            "status": e.status,
                            "detail": redact_sensitive_text(e.detail),
                        }
                        for e in self.entries
                    ],
                    indent=2,
                    ensure_ascii=False,
                )
                atomic_write_text(Path(target), payload, mode=0o600)
        dialog.destroy()

    def _on_clear(self, _item: Gtk.MenuItem) -> None:
        confirm = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr("İşlem geçmişi temizlensin mi?", "Clear action history?"),
        )
        confirm.get_style_context().add_class("kit-window")
        resp = confirm.run()
        confirm.destroy()
        if resp == Gtk.ResponseType.YES:
            self.history_store.clear()
            self.reload()
