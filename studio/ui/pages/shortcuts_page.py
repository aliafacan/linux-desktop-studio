"""Redesigned Desktop Shortcuts (Launchers) master-detail page (Faz 6.4)."""

from __future__ import annotations

from studio.ui.presentation import StudioPageHeader

from pathlib import Path
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gtk, Pango

from zorin_ui.gtk3 import empty_state, resolve_symbolic_icon

from desktop_entries import DesktopEntryInfo as DesktopEntry
from i18n import t
from studio.ui.components import status_badge


class ShortcutsPageController:
    """Modern master-detail controller for Desktop Shortcuts (.desktop files)."""

    def __init__(self, window, container: Gtk.Box) -> None:
        self.window = window
        self.container = container
        self.entries: list[DesktopEntry] = []
        self.selected_entry: DesktopEntry | None = None
        self.search_text = ""
        self._dirty = False
        self._loading_form = False
        self._narrow_showing_detail = False
        self._has_loaded = False
        self._build_ui()

    def _lang(self) -> str:
        return self.window.preferences.language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self._lang() == "tr" else en_text

    def _build_ui(self) -> None:
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.START)
        self.reload_btn = Gtk.Button(label=self._tr("Yenile", "Refresh"))
        self.reload_btn.get_style_context().add_class("kit-secondary-action")
        self.reload_btn.connect("clicked", lambda _b: self.reload(preserve_selection=True))
        actions.pack_start(self.reload_btn, False, False, 0)

        self.header = StudioPageHeader(
            t(self._lang(), "desktop_entries_title"),
            t(self._lang(), "desktop_entries_subtitle"),
            actions=actions,
        )
        self.container.pack_start(self.header, False, False, 0)

        # Responsive master-detail stack/paned
        self.master_detail_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.master_detail_box.set_vexpand(True)
        self.container.pack_start(self.master_detail_box, True, True, 0)

        # Left pane: search + listbox
        self.left_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.left_pane.set_size_request(280, -1)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(self._tr("Kısayol ara...", "Search shortcuts..."))
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.left_pane.pack_start(self.search_entry, False, False, 0)

        self.list_stack = Gtk.Stack()
        self.list_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.list_stack.set_vexpand(True)
        self.left_pane.pack_start(self.list_stack, True, True, 0)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(260)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.get_style_context().add_class("kit-list-card")
        self.listbox.connect("row-selected", self._on_row_selected)
        scroller.add(self.listbox)
        self.list_stack.add_named(scroller, "list")

        self.empty_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_stack.add_named(self.empty_holder, "empty")

        self.master_detail_box.pack_start(self.left_pane, False, True, 0)

        # Right pane: detail editor card (or empty selection prompt)
        self.right_stack = Gtk.Stack()
        self.right_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.right_stack.set_hexpand(True)
        self.master_detail_box.pack_start(self.right_stack, True, True, 0)

        self.no_sel_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.selection_prompt = Gtk.Label(xalign=0, wrap=True)
        self.selection_prompt.get_style_context().add_class("dim-label")
        self.no_sel_holder.pack_start(self.selection_prompt, False, False, 0)
        self.right_stack.add_named(self.no_sel_holder, "empty")

        detail_scroll = Gtk.ScrolledWindow()
        detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        detail_scroll.set_propagate_natural_width(False)
        self.detail_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.detail_card.get_style_context().add_class("ds-surface")

        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.back_btn = Gtk.Button(label=self._tr("← Listeye Dön", "← Back to List"))
        self.back_btn.get_style_context().add_class("flat")
        self.back_btn.set_no_show_all(True)
        self.back_btn.connect("clicked", self._on_back_to_list)
        top_bar.pack_start(self.back_btn, False, False, 0)

        self.icon_preview = self._build_icon_image("", 48)
        top_bar.pack_start(self.icon_preview, False, False, 0)

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.detail_title = Gtk.Label(label="", xalign=0)
        self.detail_title.get_style_context().add_class("ds-section-title")
        self.detail_title.set_ellipsize(Pango.EllipsizeMode.END)
        self.detail_path_lbl = Gtk.Label(label="", xalign=0)
        self.detail_path_lbl.get_style_context().add_class("dim-label")
        self.detail_path_lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        title_col.pack_start(self.detail_title, False, False, 0)
        title_col.pack_start(self.detail_path_lbl, False, False, 0)
        top_bar.pack_start(title_col, True, True, 0)

        self.dirty_badge = status_badge(self._tr("Kaydedilmemiş Değişiklikler", "Unsaved Changes"), role="warning")
        self.dirty_badge.set_no_show_all(True)
        self.dirty_badge.hide()
        top_bar.pack_end(self.dirty_badge, False, False, 0)
        self.detail_card.pack_start(top_bar, False, False, 0)

        # Group 1: Identity
        grp1_lbl = self.identity_title = Gtk.Label(xalign=0)
        grp1_lbl.get_style_context().add_class("kit-caption")
        grp1_lbl.get_style_context().add_class("dim-label")
        self.detail_card.pack_start(grp1_lbl, False, False, 0)

        form1 = Gtk.Grid(column_spacing=12, row_spacing=8)
        self.display_name_entry = Gtk.Entry()
        self.display_name_entry.set_hexpand(True)
        self.file_name_entry = Gtk.Entry()
        self.file_name_entry.set_hexpand(True)
        self.comment_entry = Gtk.Entry()
        self.comment_entry.set_hexpand(True)
        self.field_labels: dict[str, tuple[Gtk.Label, Gtk.Entry]] = {}
        for idx, (key, w) in enumerate((
            ("desktop_display_name", self.display_name_entry),
            ("desktop_file_name", self.file_name_entry),
            ("desktop_comment", self.comment_entry),
        )):
            lbl = Gtk.Label(xalign=0, wrap=True)
            self.field_labels[key] = (lbl, w)
            form1.attach(lbl, 0, idx, 1, 1)
            form1.attach(w, 1, idx, 1, 1)
            w.connect("changed", self._on_form_changed)
        self.detail_card.pack_start(form1, False, False, 0)

        # Group 2: Execution & Icon
        grp2_lbl = self.command_title = Gtk.Label(xalign=0)
        grp2_lbl.get_style_context().add_class("kit-caption")
        grp2_lbl.get_style_context().add_class("dim-label")
        self.detail_card.pack_start(grp2_lbl, False, False, 0)

        form2 = Gtk.Grid(column_spacing=12, row_spacing=8)
        self.icon_entry = Gtk.Entry()
        self.icon_entry.set_hexpand(True)
        self.icon_entry.connect("changed", self._on_icon_changed)
        self.icon_entry.connect("changed", self._on_form_changed)

        icon_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        icon_row.pack_start(self.icon_entry, True, True, 0)
        self.browse_icon_btn = Gtk.Button(label=t(self._lang(), "desktop_browse_icon"))
        self.browse_icon_btn.connect("clicked", self._on_choose_icon)
        icon_row.pack_start(self.browse_icon_btn, False, False, 0)
        self.clear_icon_btn = Gtk.Button(label=t(self._lang(), "desktop_icon_clear"))
        self.clear_icon_btn.connect("clicked", lambda _b: self.icon_entry.set_text(""))
        icon_row.pack_start(self.clear_icon_btn, False, False, 0)

        self.exec_entry = Gtk.Entry()
        self.exec_entry.set_hexpand(True)
        self.exec_entry.connect("changed", self._on_form_changed)

        icon_label = Gtk.Label(xalign=0, wrap=True)
        command_label = Gtk.Label(xalign=0, wrap=True)
        self.field_labels["desktop_icon"] = (icon_label, self.icon_entry)
        self.field_labels["desktop_exec"] = (command_label, self.exec_entry)
        form2.attach(icon_label, 0, 0, 1, 1)
        form2.attach(icon_row, 1, 0, 1, 1)
        form2.attach(command_label, 0, 1, 1, 1)
        form2.attach(self.exec_entry, 1, 1, 1, 1)
        self.detail_card.pack_start(form2, False, False, 0)

        # Action row
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        self.discard_btn = Gtk.Button(label=self._tr("Geri Al", "Discard"))
        self.discard_btn.connect("clicked", self._on_discard)
        self.save_btn = Gtk.Button(label=t(self._lang(), "desktop_save"))
        self.save_btn.get_style_context().add_class("suggested-action")
        self.save_btn.connect("clicked", self._on_save)
        btn_row.pack_start(self.discard_btn, False, False, 0)
        btn_row.pack_start(self.save_btn, False, False, 0)
        self.detail_card.pack_start(btn_row, False, False, 0)

        self.status_label = Gtk.Label(label="", xalign=0)
        self.status_label.set_line_wrap(True)
        self.detail_card.pack_start(self.status_label, False, False, 0)

        detail_scroll.add(self.detail_card)
        self.right_stack.add_named(detail_scroll, "detail")

    def _is_narrow_window(self) -> bool:
        get_size = getattr(self.window, "get_size", None)
        if callable(get_size):
            try:
                return int(get_size()[0]) < 1000
            except Exception:
                return False
        return False

    def sync_responsive_mode(self) -> None:
        narrow = self._is_narrow_window()
        self.back_btn.set_visible(narrow)
        if not narrow:
            self._narrow_showing_detail = False
            has_results = self.list_stack.get_visible_child_name() == "list"
            self.left_pane.set_hexpand(not has_results)
            self.left_pane.set_size_request(260 if has_results else -1, -1)
            self.left_pane.set_visible(True)
            self.right_stack.set_visible(has_results)
        else:
            self.left_pane.set_size_request(-1, -1)
            self.left_pane.set_hexpand(True)
            if self._narrow_showing_detail and self.selected_entry is not None:
                self.left_pane.set_visible(False)
                self.right_stack.set_visible(True)
            else:
                self.left_pane.set_visible(True)
                self.right_stack.set_visible(False)

    def _on_back_to_list(self, _btn: Gtk.Button) -> None:
        if self._confirm_leave_dirty():
            self._narrow_showing_detail = False
            self.listbox.handler_block_by_func(self._on_row_selected)
            self.listbox.unselect_all()
            self.listbox.handler_unblock_by_func(self._on_row_selected)
            self.sync_responsive_mode()

    def _build_icon_image(self, icon_name: str, size: int = 32) -> Gtk.Image:
        if icon_name:
            if Path(icon_name).is_file():
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_name, size, size, True)
                    return Gtk.Image.new_from_pixbuf(pb)
                except Exception:
                    pass
            theme = Gtk.IconTheme.get_default()
            if theme is not None and theme.has_icon(icon_name):
                img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DND)
                img.set_pixel_size(size)
                return img
        img = Gtk.Image.new_from_icon_name(
            resolve_symbolic_icon("application-x-desktop"),
            Gtk.IconSize.DND,
        )
        img.set_pixel_size(size)
        return img

    def refresh_texts(self) -> None:
        self.header.set_texts(t(self._lang(), "desktop_entries_title"), t(self._lang(), "desktop_entries_subtitle"))
        self.reload_btn.set_label(self._tr("Yenile", "Refresh"))
        self.search_entry.set_placeholder_text(self._tr("Kısayol ara...", "Search shortcuts..."))
        self.save_btn.set_label(t(self._lang(), "desktop_save"))
        self.discard_btn.set_label(self._tr("Geri Al", "Discard"))
        self.browse_icon_btn.set_label(t(self._lang(), "desktop_browse_icon"))
        self.clear_icon_btn.set_label(t(self._lang(), "desktop_icon_clear"))
        self.back_btn.set_label(self._tr("Listeye Dön", "Back to List"))
        self.identity_title.set_text(self._tr("Temel Bilgiler", "General"))
        self.command_title.set_text(self._tr("Komut ve Simge", "Command and Icon"))
        self.dirty_badge.set_text(self._tr("Kaydedilmemiş Değişiklikler", "Unsaved Changes"))
        self.selection_prompt.set_text(self._tr("Düzenlemek için bir kısayol seçin.", "Select a shortcut to edit."))
        for key, (label, entry) in self.field_labels.items():
            text = t(self._lang(), key)
            label.set_text(text)
            entry.get_accessible().set_name(text)
        if not self._has_loaded:
            self.reload(preserve_selection=True)
        elif self.list_stack.get_visible_child_name() == "empty":
            self._render_list(self.window.selected_desktop_path)

    def reload(self, preserve_selection: bool = False) -> None:
        selected_path = self.window.selected_desktop_path if preserve_selection else None
        self.entries = self.window.desktop_store.list_entries()
        self._has_loaded = True
        self.window.desktop_item_count = len(self.entries)
        self._render_list(selected_path)

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.search_text = entry.get_text().strip().casefold()
        self._render_list(self.window.selected_desktop_path)

    def _render_list(self, selected_path: str | None = None) -> None:
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)

        filtered = [
            e
            for e in self.entries
            if not self.search_text
            or self.search_text in f"{e.display_name} {e.file_name} {e.comment}".casefold()
        ]

        if not filtered:
            for child in list(self.empty_holder.get_children()):
                self.empty_holder.remove(child)
            self.empty_holder.pack_start(
                empty_state(
                    self._tr("Masaüstü kısayolu yok", "No desktop shortcuts"),
                    self._tr("Masaüstünde görüntülenecek .desktop kısayolu bulunamadı.", "No .desktop shortcuts found on Desktop."),
                    icon_name="application-x-desktop-symbolic",
                ),
                True,
                True,
                0,
            )
            self.empty_holder.show_all()
            self.list_stack.set_visible_child_name("empty")
            self.selected_entry = None
            self.window.selected_desktop_path = None
            self.right_stack.set_visible_child_name("empty")
            self.sync_responsive_mode()
            return

        target_row: Gtk.ListBoxRow | None = None
        for entry in filtered:
            row = Gtk.ListBoxRow()
            row._desktop_entry = entry  # type: ignore[attr-defined]
            hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hbox.pack_start(self._build_icon_image(entry.icon, 32), False, False, 0)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lbl = Gtk.Label(label=entry.display_name, xalign=0)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            sub = Gtk.Label(label=entry.file_name, xalign=0)
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            sub.get_style_context().add_class("dim-label")
            col.pack_start(lbl, False, False, 0)
            col.pack_start(sub, False, False, 0)
            hbox.pack_start(col, True, True, 0)

            row.add(hbox)
            self.listbox.add(row)
            if selected_path and entry.path == selected_path:
                target_row = row

        self.listbox.show_all()
        self.list_stack.set_visible_child_name("list")
        if target_row is None and filtered and not self._is_narrow_window():
            target_row = self.listbox.get_children()[0]
        if target_row is not None:
            self.listbox.select_row(target_row)
        else:
            self.right_stack.set_visible_child_name("empty")
        self.sync_responsive_mode()

    def _confirm_leave_dirty(self) -> bool:
        if not self._dirty:
            return True
        dialog = Gtk.MessageDialog(
            transient_for=self.window if isinstance(self.window, Gtk.Window) else None,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text=self._tr(
                "Kaydedilmemiş değişiklikler var",
                "You have unsaved changes",
            ),
        )
        dialog.format_secondary_text(
            self._tr(
                "Başka bir kısayola geçmeden önce değişiklikleri kaydetmek ister misiniz?",
                "Do you want to save your changes before switching shortcuts?",
            )
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(self._tr("İptal", "Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Vazgeç", "Discard"), Gtk.ResponseType.NO)
        save_b = dialog.add_button(self._tr("Kaydet", "Save"), Gtk.ResponseType.ACCEPT)
        save_b.get_style_context().add_class("suggested-action")
        resp = dialog.run()
        dialog.destroy()
        if resp == Gtk.ResponseType.ACCEPT:
            self._on_save(self.save_btn)
            return not self._dirty
        if resp == Gtk.ResponseType.NO:
            self._set_dirty(False)
            return True
        return False

    def _reselect_current_entry(self) -> None:
        if self.selected_entry is None:
            return
        self.listbox.handler_block_by_func(self._on_row_selected)
        try:
            for row in self.listbox.get_children():
                ent = getattr(row, "_desktop_entry", None)
                if ent is not None and ent.path == self.selected_entry.path:
                    self.listbox.select_row(row)
                    break
        finally:
            self.listbox.handler_unblock_by_func(self._on_row_selected)

    def _on_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        entry: DesktopEntry | None = getattr(row, "_desktop_entry", None)
        if entry is None:
            return
        if self.selected_entry is not None and entry.path != self.selected_entry.path:
            if not self._confirm_leave_dirty():
                self._reselect_current_entry()
                return

        self.selected_entry = entry
        self.window.selected_desktop_path = entry.path
        self._populate_form(entry)
        self.detail_card.show_all()
        self.right_stack.show_all()
        self.right_stack.set_visible_child_name("detail")
        if self._is_narrow_window():
            self._narrow_showing_detail = True
            self.sync_responsive_mode()

    def _populate_form(self, entry: DesktopEntry) -> None:
        self._loading_form = True
        try:
            self.detail_title.set_text(entry.display_name)
            self.detail_path_lbl.set_text(entry.path)
            self.display_name_entry.set_text(entry.display_name)
            self.file_name_entry.set_text(entry.file_name)
            self.icon_entry.set_text(entry.icon)
            self.exec_entry.set_text(entry.exec_command)
            self.comment_entry.set_text(entry.comment)
            self._update_icon_preview(entry.icon)
            self.status_label.set_text("")
        finally:
            self._loading_form = False
        self._set_dirty(False)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.dirty_badge.set_visible(dirty)
        self.discard_btn.set_sensitive(dirty)

    def _on_form_changed(self, *_args) -> None:
        if self._loading_form or self.selected_entry is None:
            return
        e = self.selected_entry
        changed = (
            self.display_name_entry.get_text() != e.display_name
            or self.file_name_entry.get_text() != e.file_name
            or self.icon_entry.get_text() != e.icon
            or self.exec_entry.get_text() != e.exec_command
            or self.comment_entry.get_text() != e.comment
        )
        self._set_dirty(changed)

    def _on_icon_changed(self, _entry: Gtk.Entry) -> None:
        self._update_icon_preview(self.icon_entry.get_text().strip())

    def _update_icon_preview(self, icon_value: str) -> None:
        if icon_value and Path(icon_value).is_file():
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_value, 48, 48, True)
                self.icon_preview.set_from_pixbuf(pb)
                return
            except Exception:
                pass
        if icon_value:
            self.icon_preview.set_from_icon_name(icon_value, Gtk.IconSize.DIALOG)
        else:
            self.icon_preview.set_from_icon_name("application-x-desktop", Gtk.IconSize.DIALOG)

    def _on_choose_icon(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title=t(self._lang(), "desktop_browse_icon"),
            parent=self.window if isinstance(self.window, Gtk.Window) else None,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.get_style_context().add_class("kit-window")
        dialog.add_button(t(self._lang(), "password_cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(self._tr("Seç", "Select"), Gtk.ResponseType.OK)
        if dialog.run() == Gtk.ResponseType.OK and dialog.get_filename():
            self.icon_entry.set_text(dialog.get_filename())
        dialog.destroy()

    def _on_discard(self, _btn: Gtk.Button) -> None:
        if self.selected_entry is not None:
            self._populate_form(self.selected_entry)

    def _on_save(self, _btn: Gtk.Button) -> None:
        if not self.selected_entry:
            return
        try:
            saved = self.window.desktop_store.save_entry(
                original_path=self.selected_entry.path,
                file_name=self.file_name_entry.get_text(),
                display_name=self.display_name_entry.get_text(),
                icon=self.icon_entry.get_text(),
                exec_command=self.exec_entry.get_text(),
                comment=self.comment_entry.get_text(),
            )
        except FileExistsError:
            self.status_label.set_text(t(self._lang(), "desktop_conflict"))
            return
        except OSError as exc:
            self.status_label.set_text(str(exc))
            return

        self.selected_entry = saved
        self.window.selected_desktop_path = saved.path
        self._set_dirty(False)
        self.reload(preserve_selection=True)
        self.status_label.set_text(t(self._lang(), "desktop_saved"))
