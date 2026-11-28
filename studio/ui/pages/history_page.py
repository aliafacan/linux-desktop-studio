"""Action History page (Faz 3)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango

from zorin_ui.gtk3 import empty_state, page_header

from studio.core.history import ActionHistoryStore


class HistoryPageController:
    """Displays redacted startup and service action history."""

    def __init__(self, window, container: Gtk.Box, history_store: ActionHistoryStore) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.refresh_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.refresh_btn.connect("clicked", lambda _b: self.reload())
        actions.pack_start(self.refresh_btn, False, False, 0)

        self.clear_btn = Gtk.Button(label=self._tr("Temizle", "Clear"))
        self.clear_btn.connect("clicked", self._on_clear)
        actions.pack_start(self.clear_btn, False, False, 0)

        self.header = page_header(
            self._tr("İşlem Geçmişi", "Action History"),
            self._tr(
                "Başlangıç ve servis yönetimi işlemlerinin maskelenmiş kaydı.",
                "Redacted record of startup and service management operations.",
            ),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.container.pack_start(self.stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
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
                "Başlangıç ve servis yönetimi işlemlerinin maskelenmiş kaydı.",
                "Redacted record of startup and service management operations.",
            ),
        )
        self.refresh_btn.set_label(self._tr("Yenile", "Refresh"))
        self.clear_btn.set_label(self._tr("Temizle", "Clear"))
        self.reload()

    def reload(self) -> None:
        entries = self.history_store.load()
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        if not entries:
            for child in self.empty_holder.get_children():
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Henüz işlem kaydı yok", "No action history yet"),
                    self._tr(
                        "Başlangıç veya servis işlemleri gerçekleştirdiğinizde burada görünür.",
                        "Startup or service operations will appear here.",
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

        status_tr = {
            "success": self._tr("Başarılı", "Success"),
            "error": self._tr("Başarısız", "Failed"),
            "partial": self._tr("Kısmi", "Partial"),
            "rolled_back": self._tr("Geri Alındı", "Rolled Back"),
        }
        action_tr = {
            "apply": self._tr("Profil Uygula", "Apply Profile"),
            "enable": self._tr("Etkinleştir", "Enable"),
            "disable": self._tr("Devre Dışı Bırak", "Disable"),
            "create": self._tr("Oluştur", "Create"),
            "update": self._tr("Güncelle", "Update"),
            "remove": self._tr("Kaldır", "Remove"),
            "export": self._tr("Dışa Aktar", "Export"),
            "start": self._tr("Başlat", "Start"),
            "stop": self._tr("Durdur", "Stop"),
            "restart": self._tr("Yeniden Başlat", "Restart"),
            "test_launch": self._tr("Test Çalıştır", "Test Launch"),
        }
        for entry in entries:
            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.set_margin_top(6)
            hbox.set_margin_bottom(6)
            hbox.set_margin_start(8)
            hbox.set_margin_end(8)
            icon_name = (
                "emblem-default-symbolic"
                if entry.status == "success"
                else ("dialog-error-symbolic" if entry.status == "error" else "dialog-warning-symbolic")
            )
            hbox.pack_start(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU), False, False, 0)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            st = status_tr.get(entry.status, entry.status)
            act = action_tr.get(entry.action, entry.action)
            lbl = Gtk.Label(
                label=f"{entry.timestamp} • {act} → {entry.target} [{st}]",
                xalign=0,
            )
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(lbl, False, False, 0)
            if entry.detail:
                det_text = entry.detail
                if self._lang() == "tr":
                    det_text = (
                        det_text.replace("ok=", "Başarılı: ")
                        .replace("failed=", "Başarısız: ")
                        .replace("rolled_back=", "Geri Alınan: ")
                    )
                det = Gtk.Label(label=det_text, xalign=0)
                det.set_line_wrap(True)
                det.get_style_context().add_class("dim-label")
                box.pack_start(det, False, False, 0)
            hbox.pack_start(box, True, True, 0)
            row.add(hbox)
            self.listbox.add(row)
        self.listbox.show_all()
        self.stack.set_visible_child_name("list")

    def _on_clear(self, _btn: Gtk.Button) -> None:
        confirm = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=self._tr("İşlem geçmişi temizlensin mi?", "Clear action history?"),
        )
        resp = confirm.run()
        confirm.destroy()
        if resp == Gtk.ResponseType.YES:
            self.history_store.clear()
            self.reload()
