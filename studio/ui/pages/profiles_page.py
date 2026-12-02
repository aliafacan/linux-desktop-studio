"""Workspace Profiles (.zdsprofile) UI page and dialogs (Faz 4)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

from pathlib import Path
import threading
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from zorin_ui.gtk3 import empty_state, info_row, inline_banner, status_label

from studio.core.atomic_io import atomic_write_json
from studio.core.history import ActionHistoryStore
from studio.profiles.collector import collect_profile
from studio.profiles.compatibility import check_profile_compatibility
from studio.profiles.diff import compare_profile_with_system
from studio.profiles.models import DiffEntry, ProfileBundle
from studio.profiles.restore import ProfileRestoreService
from studio.profiles.rollback import RollbackStore
from studio.profiles.store import ProfileStore
from studio.ui.components import information_row, responsive_flowbox, section_title, settings_group

CATEGORY_LABELS: tuple[tuple[str, str, str], ...] = (
    ("gnome_appearance", "GNOME Görünümü", "GNOME Appearance"),
    ("gnome_windows", "Pencere ve Çalışma Ortamı", "Windows & Workspace"),
    ("shortcuts", "Klavye Kısayolları", "Keyboard Shortcuts"),
    ("extensions", "GNOME Eklentileri", "GNOME Extensions"),
    ("layouts", "Masaüstü Yerleşimleri", "Desktop Layouts"),
    ("startup", "Başlangıç Tercihleri", "Startup Preferences"),
    ("services", "Kullanıcı Servis Tercihleri", "User Service Preferences"),
    ("applications", "Uygulama Envanteri (SourceDock schema: 1)", "Application Inventory (SourceDock schema: 1)"),
    ("tools", "Zorin Araç Ayarları", "Zorin Tool Settings"),
)


class ProfilesPageController:
    """Manages the Workspace Profiles (.zdsprofile) page and dialogs."""

    def __init__(
        self,
        window,
        container: Gtk.Box,
        history_store: ActionHistoryStore,
        *,
        profile_store: ProfileStore | None = None,
        rollback_store: RollbackStore | None = None,
        restore_service: ProfileRestoreService | None = None,
    ) -> None:
        self.window = window
        self.container = container
        self.history_store = history_store
        self.profile_store = profile_store or ProfileStore()
        self.rollback_store = rollback_store or RollbackStore()
        self.restore_service = restore_service or ProfileRestoreService(
            rollback_store=self.rollback_store,
            history_store=self.history_store,
        )
        self.profiles: list[ProfileBundle] = []
        self.selected_profile: ProfileBundle | None = None
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.new_btn = Gtk.Button(label=self._tr("Yeni Profil", "New Profile"))
        self.new_btn.get_style_context().add_class("suggested-action")
        self.new_btn.connect("clicked", self._on_new_profile)
        actions.pack_start(self.new_btn, False, False, 0)

        self.import_btn = Gtk.Button(label=self._tr("İçe Aktar", "Import"))
        self.import_btn.connect("clicked", self._on_import_profile)
        actions.pack_start(self.import_btn, False, False, 0)

        self.rollbacks_btn = Gtk.Button(label=self._tr("Geri Dönüş Noktaları", "Rollback Points"))
        self.rollbacks_btn.connect("clicked", self._on_open_rollbacks)
        actions.pack_start(self.rollbacks_btn, False, False, 0)

        self.header = StudioPageHeader(
            self._tr("Çalışma Ortamı Profilleri", "Workspace Profiles"),
            self._tr(
                "Seçmeli .zdsprofile yedekleri oluşturun, karşılaştırın ve güvenli biçimde uygulayın.",
                "Create, compare, and safely apply selective .zdsprofile backups.",
            ),
            actions=actions,
        )
        self.header.set_stack_actions_on_narrow()
        self.container.pack_start(self.header, False, False, 0)

        self.status_lbl = status_label("", role="info", language=self._lang())
        self.container.pack_start(self.status_lbl, False, False, 0)

        self.recovery_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.container.pack_start(self.recovery_slot, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.container.pack_start(self.stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_min_content_height(260)
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller.add(self.listbox)
        self.stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.stack.add_named(self.empty_holder, "empty")

        self.action_bar = responsive_flowbox(max_per_line=5)
        self.action_bar.get_style_context().add_class("studio-toolbar")
        self.action_bar.set_no_show_all(True)
        self.compare_btn = Gtk.Button(label=self._tr("Karşılaştır / Uygula", "Compare / Apply"))
        self.compare_btn.get_style_context().add_class("suggested-action")
        self.compare_btn.connect("clicked", self._on_compare_and_apply)
        self.export_btn = Gtk.Button(label=self._tr("Dışa Aktar", "Export"))
        self.export_btn.connect("clicked", self._on_export_profile)
        self.rename_btn = Gtk.Button(label=self._tr("Yeniden Adlandır", "Rename"))
        self.rename_btn.connect("clicked", self._on_rename_profile)
        self.dup_btn = Gtk.Button(label=self._tr("Kopyala", "Duplicate"))
        self.dup_btn.connect("clicked", self._on_duplicate_profile)
        self.del_btn = Gtk.Button(label=self._tr("Sil", "Delete"))
        self.del_btn.get_style_context().add_class("destructive-action")
        self.del_btn.connect("clicked", self._on_delete_profile)

        for b in (self.compare_btn, self.export_btn, self.rename_btn, self.dup_btn, self.del_btn):
            b.set_sensitive(False)
            self.action_bar.add(b)
        self.container.pack_start(self.action_bar, False, False, 0)
        for child in self.action_bar.get_children():
            child.show_all()

        self.detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.detail_box.get_style_context().add_class("ds-surface")
        self.container.pack_start(self.detail_box, False, False, 0)

    def refresh_texts(self) -> None:
        self.header.set_texts(
            self._tr("Çalışma Ortamı Profilleri", "Workspace Profiles"),
            self._tr(
                "Seçmeli .zdsprofile yedekleri oluşturun, karşılaştırın ve güvenli biçimde uygulayın.",
                "Create, compare, and safely apply selective .zdsprofile backups.",
            ),
        )
        self.new_btn.set_label(self._tr("Yeni Profil", "New Profile"))
        self.import_btn.set_label(self._tr("İçe Aktar", "Import"))
        self.rollbacks_btn.set_label(self._tr("Geri Dönüş Noktaları", "Rollback Points"))
        self.compare_btn.set_label(self._tr("Karşılaştır / Uygula", "Compare / Apply"))
        self.export_btn.set_label(self._tr("Dışa Aktar", "Export"))
        self.rename_btn.set_label(self._tr("Yeniden Adlandır", "Rename"))
        self.dup_btn.set_label(self._tr("Kopyala", "Duplicate"))
        self.del_btn.set_label(self._tr("Sil", "Delete"))
        self.reload()

    def reload(self) -> None:
        self._refresh_recovery_banner()
        selected_id = self.selected_profile.manifest.profile_id if self.selected_profile else None
        self.profiles = self.profile_store.list_profiles()
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        self.selected_profile = None
        self._update_buttons()

        if not self.profiles:
            self.action_bar.hide()
            for child in self.empty_holder.get_children():
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Kayıtlı profil yok", "No saved profiles"),
                    self._tr(
                        "Mevcut çalışma ortamınızı seçmeli olarak yedeklemek için 'Yeni Profil'e tıklayın.",
                        "Click 'New Profile' to selectively back up your current workspace.",
                    ),
                    icon_name="user-bookmarks-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.stack.set_visible_child_name("empty")
            return
        selected_row = None
        for bundle in self.profiles:
            m = bundle.manifest
            row = Gtk.ListBoxRow()
            row._profile_bundle = bundle  # type: ignore[attr-defined]
            card = info_row(
                m.name,
                f"{m.updated_at or m.created_at} • {len(m.selected_components)} "
                + self._tr("bileşen", "components")
                + (f" • {m.source_distro}" if m.source_distro else ""),
                icon_name=m.icon or "folder-saved-search-symbolic",
                css_class=None,
            )
            row.add(card)
            self.listbox.add(row)
            if m.profile_id == selected_id:
                selected_row = row
        self.listbox.show_all()
        self.stack.set_visible_child_name("list")
        if selected_row is not None:
            self.listbox.select_row(selected_row)

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        self.selected_profile = getattr(row, "_profile_bundle", None) if row is not None else None
        self._update_buttons()

    def _update_buttons(self) -> None:
        has_sel = self.selected_profile is not None
        self.action_bar.set_visible(has_sel)
        for b in (self.compare_btn, self.export_btn, self.rename_btn, self.dup_btn, self.del_btn):
            b.set_sensitive(has_sel)
        for child in self.detail_box.get_children():
            self.detail_box.remove(child)
        if self.selected_profile is not None:
            m = self.selected_profile.manifest
            detail = settings_group()
            detail.set_spacing(4)
            self.detail_box.pack_start(section_title(self._tr("Profil Ayrıntıları", "Profile Details")), False, False, 0)
            detail.pack_start(information_row(self._tr("Açıklama", "Description"), m.description or "—"), False, False, 0)
            detail.pack_start(information_row("GNOME", m.gnome_version or "—"), False, False, 0)
            detail.pack_start(information_row(self._tr("Masaüstü Ortamı", "Desktop Environment"), m.desktop_env or "—"), False, False, 0)
            self.detail_box.pack_start(detail, False, False, 0)
            self.detail_box.show_all()

    def _on_new_profile(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.Dialog(
            title=self._tr("Yeni Çalışma Ortamı Profili", "New Workspace Profile"),
            transient_for=self.window,
            modal=True,
        )
        dialog.set_default_size(520, 480)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Oluştur", "Create"), Gtk.ResponseType.OK)

        box = dialog.get_content_area()
        box.set_spacing(10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(14)
        box.set_margin_end(14)

        name_entry = Gtk.Entry()
        name_entry.set_placeholder_text(self._tr("Örn: İş Masaüstü", "e.g. Work Desktop"))
        desc_entry = Gtk.Entry()
        desc_entry.set_placeholder_text(self._tr("İsteğe bağlı açıklama", "Optional description"))
        box.pack_start(Gtk.Label(label=self._tr("Profil Adı", "Profile Name"), xalign=0), False, False, 0)
        box.pack_start(name_entry, False, False, 0)
        box.pack_start(Gtk.Label(label=self._tr("Açıklama", "Description"), xalign=0), False, False, 0)
        box.pack_start(desc_entry, False, False, 0)
        box.pack_start(Gtk.Label(label=self._tr("Yedeklenecek Kategoriler", "Categories to Back Up"), xalign=0), False, False, 4)

        checks: dict[str, Gtk.CheckButton] = {}
        for key, tr_lbl, en_lbl in CATEGORY_LABELS:
            chk = Gtk.CheckButton(label=self._tr(tr_lbl, en_lbl))
            chk.set_active(key in {"gnome_appearance", "gnome_windows", "layouts", "tools"})
            checks[key] = chk
            box.pack_start(chk, False, False, 0)

        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            pname = name_entry.get_text().strip() or "Profile"
            pdesc = desc_entry.get_text().strip()
            selected = {k for k, c in checks.items() if c.get_active()}
            dialog.destroy()
            self._collect_and_save_async(pname, pdesc, selected)
            return
        dialog.destroy()

    def _collect_and_save_async(self, name: str, description: str, selected_categories: set[str]) -> None:
        self.status_lbl.set_text(self._tr("Profil toplanıyor...", "Collecting profile..."))

        def worker() -> None:
            bundle = collect_profile(name=name, description=description, selected_categories=selected_categories)
            self.profile_store.save_profile(bundle)
            GLib.idle_add(self._on_profile_collected, bundle)

        threading.Thread(target=worker, daemon=True).start()

    def _on_profile_collected(self, bundle: ProfileBundle) -> bool:
        self.status_lbl.set_text(
            self._tr(f"Profil kaydedildi: {bundle.manifest.name}", f"Profile saved: {bundle.manifest.name}")
        )
        self.reload()
        return False

    def _on_import_profile(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title=self._tr("Profil İçe Aktar (.zdsprofile)", "Import Profile (.zdsprofile)"),
            parent=self.window,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("İçe Aktar", "Import"), Gtk.ResponseType.OK)
        if dialog.run() == Gtk.ResponseType.OK:
            src = dialog.get_filename()
            if src:
                try:
                    bundle = self.profile_store.import_profile_file(Path(src))
                    self.status_lbl.set_text(
                        self._tr(
                            f"İçe aktarıldı (pasif): {bundle.manifest.name}",
                            f"Imported (passive): {bundle.manifest.name}",
                        )
                    )
                    self.reload()
                except Exception as exc:
                    self.status_lbl.set_text(str(exc))
        dialog.destroy()

    def _on_export_profile(self, _btn: Gtk.Button) -> None:
        if self.selected_profile is None:
            return
        dialog = Gtk.FileChooserDialog(
            title=self._tr("Profili Dışa Aktar", "Export Profile"),
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        dialog.set_current_name(f"{self.selected_profile.manifest.profile_id}.zdsprofile")
        if dialog.run() == Gtk.ResponseType.OK:
            dest = dialog.get_filename()
            if dest:
                self.profile_store.export_profile_file(self.selected_profile.manifest.profile_id, Path(dest))
        dialog.destroy()

    def _on_rename_profile(self, _btn: Gtk.Button) -> None:
        if self.selected_profile is None:
            return
        dialog = Gtk.Dialog(title=self._tr("Yeniden Adlandır", "Rename"), transient_for=self.window, modal=True)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.OK)
        entry = Gtk.Entry(text=self.selected_profile.manifest.name)
        dialog.get_content_area().pack_start(entry, False, False, 10)
        dialog.show_all()
        if dialog.run() == Gtk.ResponseType.OK:
            self.profile_store.rename_profile(self.selected_profile.manifest.profile_id, entry.get_text())
            self.reload()
        dialog.destroy()

    def _on_duplicate_profile(self, _btn: Gtk.Button) -> None:
        if self.selected_profile is None:
            return
        self.profile_store.duplicate_profile(
            self.selected_profile.manifest.profile_id,
            self._tr(f"{self.selected_profile.manifest.name} (Kopya)", f"{self.selected_profile.manifest.name} (Copy)"),
        )
        self.reload()

    def _on_delete_profile(self, _btn: Gtk.Button) -> None:
        if self.selected_profile is None:
            return
        profile = self.selected_profile.manifest
        dialog = Gtk.MessageDialog(
            transient_for=self.window, modal=True, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE, text=self._tr("Profil silinsin mi?", "Delete this profile?"),
        )
        dialog.format_secondary_text(profile.name)
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        delete = dialog.add_button(self._tr("Sil", "Delete"), Gtk.ResponseType.ACCEPT)
        delete.get_style_context().add_class("destructive-action")
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT:
            self.profile_store.delete_profile(profile.profile_id)
            self.reload()

    def _on_compare_and_apply(self, _btn: Gtk.Button) -> None:
        bundle = self.selected_profile
        if bundle is None:
            return
        compat = check_profile_compatibility(bundle)
        diffs = compare_profile_with_system(bundle)

        dialog = Gtk.Dialog(
            title=self._tr(f"Karşılaştır ve Uygula: {bundle.manifest.name}", f"Compare & Apply: {bundle.manifest.name}"),
            transient_for=self.window,
            modal=True,
        )
        dialog.set_default_size(780, 540)
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CANCEL)
        apply_btn = dialog.add_button(self._tr("Seçilenleri Uygula", "Apply Selected"), Gtk.ResponseType.OK)
        apply_btn.set_sensitive(compat.compatible)

        area = dialog.get_content_area()
        area.set_spacing(10)
        area.set_margin_top(12)
        area.set_margin_bottom(12)
        area.set_margin_start(14)
        area.set_margin_end(14)

        area.pack_start(
            inline_banner(
                self._tr(
                    "Bütünlük kontrolü (SHA-256) yalnızca dosya bozulmasını tespit eder; profilin güvenilir bir kaynaktan geldiğini doğrulamaz.",
                    "Integrity checksums (SHA-256) only detect file corruption; they do not verify a trusted origin.",
                ),
                role="info",
                language=self._lang(),
            ),
            False,
            False,
            0,
        )
        for warn in compat.warnings:
            area.pack_start(inline_banner(warn, role="warning", language=self._lang()), False, False, 0)

        if "applications/inventory.json" in bundle.components:
            sd_btn = Gtk.Button(
                label=self._tr("Eksik Uygulamalar için SourceDock Önizlemesi", "Preview Missing Apps in SourceDock")
            )
            feedback = Gtk.Label(xalign=0, wrap=True)

            def _handoff_to_sourcedock(_b):
                export_path = self.profile_store.profiles_dir / f".{bundle.manifest.profile_id}-apps.json"
                try:
                    atomic_write_json(export_path, bundle.components["applications/inventory.json"], mode=0o600)
                except OSError:
                    feedback.set_text(self._tr("Uygulama listesi hazırlanamadı.", "Could not prepare the application list."))
                    return
                self.window.request_sourcedock("restore", export_path, feedback=feedback)

            sd_btn.connect("clicked", _handoff_to_sourcedock)
            area.pack_start(sd_btn, False, False, 0)
            area.pack_start(feedback, False, False, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        diff_list = Gtk.ListBox()
        diff_list.set_selection_mode(Gtk.SelectionMode.NONE)
        item_checks: list[tuple[DiffEntry, Gtk.CheckButton]] = []
        for entry in diffs:
            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.set_margin_top(6)
            hbox.set_margin_bottom(6)
            hbox.set_margin_start(8)
            hbox.set_margin_end(8)
            chk = Gtk.CheckButton()
            chk.set_active(entry.selected)
            chk.set_sensitive(entry.status not in {"missing_dependency", "incompatible", "unsupported"})
            hbox.pack_start(chk, False, False, 0)
            lbl = Gtk.Label(
                label=f"[{entry.status.upper()}] {entry.label}: {entry.current_value} → {entry.profile_value}"
                + (f" ({entry.detail})" if entry.detail else ""),
                xalign=0,
            )
            lbl.set_line_wrap(True)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            hbox.pack_start(lbl, True, True, 0)
            row.add(hbox)
            diff_list.add(row)
            item_checks.append((entry, chk))
        scroller.add(diff_list)
        area.pack_start(scroller, True, True, 0)

        dialog.show_all()
        resp = dialog.run()
        selected_entries = [e for e, c in item_checks if c.get_active()]
        dialog.destroy()

        if resp != Gtk.ResponseType.OK or not selected_entries:
            return

        risky_selected = [e for e in selected_entries if e.risky]
        if risky_selected:
            confirm = Gtk.MessageDialog(
                transient_for=self.window,
                modal=True,
                message_type=Gtk.MessageType.WARNING,
                buttons=Gtk.ButtonsType.YES_NO,
                text=self._tr(
                    f"{len(risky_selected)} riskli değişiklik (komut/servis/eklenti) seçildi. Onaylıyor musunuz?",
                    f"{len(risky_selected)} risky change(s) (commands/services/extensions) selected. Confirm?",
                ),
            )
            c_resp = confirm.run()
            confirm.destroy()
            if c_resp != Gtk.ResponseType.YES:
                return

        selected_ids = {e.item_id for e in selected_entries}
        self._apply_async(bundle, selected_ids)

    def _apply_async(self, bundle: ProfileBundle, selected_ids: set[str]) -> None:
        self.status_lbl.set_text(self._tr("Profil uygulanıyor...", "Applying profile..."))

        def worker() -> None:
            report = self.restore_service.apply_profile(bundle, selected_ids)
            GLib.idle_add(self._on_apply_finished, report)

        threading.Thread(target=worker, daemon=True).start()

    def _on_apply_finished(self, report) -> bool:
        summary = (
            f"Succeeded: {len(report.succeeded)} | Failed: {len(report.failed)} | "
            f"Skipped: {len(report.skipped)} | Rolled Back: {len(report.rolled_back)} | "
            f"Non-rollbackable: {len(report.non_rollbackable)}"
        )
        self.status_lbl.set_text(summary)
        return False

    def _on_open_rollbacks(self, _btn: Gtk.Button) -> None:
        points = self.rollback_store.list_rollback_points()
        dialog = Gtk.Dialog(
            title=self._tr("Geri Dönüş Noktaları", "Rollback Points"),
            transient_for=self.window,
            modal=True,
        )
        dialog.set_default_size(640, 380)
        dialog.add_button(self._tr("Kapat", "Close"), Gtk.ResponseType.CLOSE)
        lb = Gtk.ListBox()
        for pt in points:
            row = Gtk.ListBoxRow()
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.set_margin_top(6)
            hbox.set_margin_bottom(6)
            hbox.set_margin_start(10)
            hbox.set_margin_end(10)
            hbox.pack_start(
                Gtk.Label(label=f"{pt.created_at} • {pt.profile_name} ({len(pt.components)} bileşen)", xalign=0),
                True,
                True,
                0,
            )
            rb_btn = Gtk.Button(label=self._tr("Geri Al", "Restore"))
            rb_btn.connect(
                "clicked",
                lambda _b, rid=pt.rollback_id: self.rollback_store.restore_rollback_point(rid),
            )
            hbox.pack_end(rb_btn, False, False, 0)
            row.add(hbox)
            lb.add(row)
        scroller = Gtk.ScrolledWindow()
        scroller.add(lb)
        dialog.get_content_area().pack_start(scroller, True, True, 0)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def _refresh_recovery_banner(self) -> None:
        for child in self.recovery_slot.get_children():
            self.recovery_slot.remove(child)
        pending = self.restore_service.detect_incomplete_restore()
        if not pending:
            return
        pname = str(pending.get("profile_name") or pending.get("profile_id") or "")
        banner = inline_banner(
            self._tr(
                f"Önceki profil uygulaması ('{pname}') yarıda kalmış görünüyor. Güvenli geri alma önerilir.",
                f"A previous profile apply ('{pname}') appears interrupted. Safe rollback is recommended.",
            ),
            role="warning",
        )
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        rec_btn = Gtk.Button(label=self._tr("Kurtar ve Geri Al", "Recover & Rollback"))
        rec_btn.get_style_context().add_class("suggested-action")
        rec_btn.connect("clicked", self._on_recover_pending)
        dis_btn = Gtk.Button(label=self._tr("Yoksay", "Dismiss"))
        dis_btn.connect("clicked", self._on_dismiss_pending)
        btn_row.pack_start(rec_btn, False, False, 0)
        btn_row.pack_start(dis_btn, False, False, 0)
        self.recovery_slot.pack_start(banner, False, False, 0)
        self.recovery_slot.pack_start(btn_row, False, False, 0)
        self.recovery_slot.show_all()

    def _on_recover_pending(self, _btn: Gtk.Button) -> None:
        res = self.restore_service.recover_incomplete_restore()
        if res is not None:
            rb_ok, rb_non = res
            self.status_lbl.set_text(
                self._tr(
                    f"Kurtarma tamamlandı ({len(rb_ok)} geri alındı, {len(rb_non)} atlandı).",
                    f"Recovery complete ({len(rb_ok)} rolled back, {len(rb_non)} skipped).",
                )
            )
        self._refresh_recovery_banner()

    def _on_dismiss_pending(self, _btn: Gtk.Button) -> None:
        self.rollback_store.clear_pending_restore()
        self._refresh_recovery_banner()
