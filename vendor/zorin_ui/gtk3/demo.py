from __future__ import annotations

import argparse
import re
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from zorin_ui import __version__
from zorin_ui.core.demo import (
    PAGE_KEYS,
    SAMPLE_LOCAL_ENTRIES,
    SAMPLE_REMOTE_ENTRIES,
    SERVICES,
    STATE_KEYS,
)
from zorin_ui.core.i18n import t
from zorin_ui.gtk3.components import empty_state, inline_banner, status_label
from zorin_ui.gtk3.theme import build_css

try:
    gi.require_version("Handy", "1")
    from gi.repository import Handy
except (ValueError, ImportError):
    Handy = None

MAIN_NAV_KEYS = ("overview", "services", "workspace", "progress", "compact", "detail", "empty", "error", "confirm")
NAV_ICONS = {
    "overview": "view-grid-symbolic",
    "services": "view-list-symbolic",
    "workspace": "drive-harddisk-symbolic",
    "progress": "emblem-synchronizing-symbolic",
    "compact": "utilities-terminal-symbolic",
    "detail": "dialog-information-symbolic",
    "empty": "folder-symbolic",
    "error": "dialog-error-symbolic",
    "confirm": "dialog-question-symbolic",
    "settings": "preferences-system-symbolic",
}
_VALID_NAME = re.compile(r"^[A-Za-z0-9_-]{3,}$")


def label(text: str, *, title: bool = False, section: bool = False, dim: bool = False, caption: bool = False) -> Gtk.Label:
    widget = Gtk.Label(label=text, xalign=0)
    widget.set_line_wrap(True)
    widget.set_selectable(False)
    if title:
        widget.get_style_context().add_class("kit-title")
    if section:
        widget.get_style_context().add_class("kit-section-title")
    if dim:
        widget.get_style_context().add_class("dim-label")
    if caption:
        widget.get_style_context().add_class("kit-caption")
    return widget


def _detect_system_dark() -> bool:
    try:
        schema_source = Gio.SettingsSchemaSource.get_default()
        if schema_source is not None and schema_source.lookup("org.gnome.desktop.interface", True) is not None:
            iface = Gio.Settings.new("org.gnome.desktop.interface")
            if iface.get_string("color-scheme") == "prefer-dark":
                return True
            if iface.get_string("gtk-theme").lower().endswith("-dark"):
                return True
    except Exception:
        pass
    settings = Gtk.Settings.get_default()
    if settings is not None:
        theme_name = settings.get_property("gtk-theme-name") or ""
        if str(theme_name).lower().endswith("-dark"):
            return True
    return False


class DemoWindow(Gtk.ApplicationWindow):
    def __init__(
        self,
        application: Gtk.Application,
        *,
        language: str,
        brand: str,
        theme: str,
        size: tuple[int, int],
        state: str = "normal",
        scale: float = 1.0,
    ):
        super().__init__(application=application)
        self.language = language
        self.brand = brand
        self.theme = theme
        self.scale = scale if scale in (0.9, 1.0, 1.1, 1.25) else 1.0
        self.preview_state = state if state in STATE_KEYS else "normal"
        self._user_sidebar_collapsed = False
        self.narrow_window = False
        self.current_page = "overview"
        self.selected_service = SERVICES[1].name
        self.service_filter = "all"
        self.service_search = ""
        self.service_states = {service.name: service.active for service in SERVICES}
        self.progress_value = 0.0
        self.progress_source = 0
        self._provider: Gtk.CssProvider | None = None
        self.set_default_size(*size)
        self.set_size_request(560, 420)
        self.narrow_window = size[0] <= 820
        self.get_style_context().add_class("kit-window")
        self.connect("size-allocate", self._on_size_allocate)
        self._build()
        self._apply_theme()

    @property
    def sidebar_collapsed(self) -> bool:
        return self.narrow_window or self._user_sidebar_collapsed

    def _build(self) -> None:
        child = self.get_child()
        if child is not None:
            self.remove(child)

        self.header = Gtk.HeaderBar()
        self.header.set_show_close_button(True)
        self.header.set_decoration_layout(":minimize,maximize,close")
        self.header.get_style_context().add_class("kit-headerbar")

        self.header_search = Gtk.SearchEntry()
        self.header_search.set_width_chars(14)
        self.header_search.set_max_width_chars(22)
        self.header_search.set_no_show_all(True)
        self.header_search.set_placeholder_text(t(self.language, "search_placeholder"))
        self.header_search.set_text(self.service_search)
        self.header_search.connect("search-changed", self._on_search_changed)
        self.header_search.connect("activate", lambda _e: self._go_page("services"))
        self.header.pack_start(self.header_search)

        active_count = sum(1 for v in self.service_states.values() if v)
        self.header_active_btn = Gtk.Button(label=str(active_count))
        self.header_active_btn.set_image(Gtk.Image.new_from_icon_name("emblem-default-symbolic", Gtk.IconSize.BUTTON))
        self.header_active_btn.set_always_show_image(True)
        self.header_active_btn.set_tooltip_text(t(self.language, "services"))
        self.header_active_btn.get_accessible().set_name(t(self.language, "services"))
        self.header_active_btn.connect("clicked", lambda *_: self._go_page("services"))
        self.header.pack_end(self.header_active_btn)

        notif_btn = Gtk.Button()
        notif_btn.get_style_context().add_class("icon-button")
        notif_btn.set_image(Gtk.Image.new_from_icon_name("mail-unread-symbolic", Gtk.IconSize.BUTTON))
        notif_btn.set_tooltip_text(t(self.language, "notifications"))
        notif_btn.get_accessible().set_name(t(self.language, "notifications"))
        notif_btn.connect("clicked", lambda *_: self._notify(t(self.language, "no_notifications")))
        self.header.pack_end(notif_btn)

        self.set_titlebar(self.header)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.add(root)
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.sidebar.get_style_context().add_class("kit-sidebar")
        self.sidebar.set_size_request(240, -1)
        root.pack_start(self.sidebar, False, False, 0)

        self.nav_labels: list[Gtk.Label] = []
        self.nav_rows: list[Gtk.Box] = []
        self.nav_buttons: dict[str, Gtk.RadioButton] = {}

        logo_btn = Gtk.Button()
        logo_btn.get_style_context().add_class("kit-logo-button")
        logo_btn.set_tooltip_text(t(self.language, "sidebar_toggle"))
        logo_btn.get_accessible().set_name(t(self.language, "sidebar_toggle"))
        logo_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        logo_img = Gtk.Image.new_from_icon_name("applications-system-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        logo_img.set_pixel_size(24)
        logo_row.pack_start(logo_img, False, False, 0)
        logo_label = Gtk.Label(label="Zorin UI Kit", xalign=0)
        logo_row.pack_start(logo_label, True, True, 0)
        logo_btn.add(logo_row)
        logo_btn.connect("clicked", self._toggle_sidebar)
        self.sidebar.pack_start(logo_btn, False, False, 0)
        self.nav_labels.append(logo_label)
        self.nav_rows.append(logo_row)

        nav_scroll = Gtk.ScrolledWindow()
        nav_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        nav_scroll.set_min_content_height(120)
        nav_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        group: Gtk.RadioButton | None = None
        for key in MAIN_NAV_KEYS:
            button, row, nav_label = self._make_nav_button(key, group)
            group = group or button
            nav_box.pack_start(button, False, False, 0)
            self.nav_labels.append(nav_label)
            self.nav_rows.append(row)
            self.nav_buttons[key] = button
        nav_scroll.add(nav_box)
        self.sidebar.pack_start(nav_scroll, True, True, 0)

        settings_nav, settings_row, settings_lbl = self._make_nav_button("settings", group)
        self.sidebar.pack_start(settings_nav, False, False, 0)
        self.nav_labels.append(settings_lbl)
        self.nav_rows.append(settings_row)
        self.nav_buttons["settings"] = settings_nav

        if self.current_page in self.nav_buttons:
            self.nav_buttons[self.current_page].set_active(True)

        self.sidebar_footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.sidebar_footer.set_halign(Gtk.Align.CENTER)
        self.sidebar_footer.set_margin_top(10)
        toolkit = f"GTK3 · v{__version__}" if Handy is None else f"GTK3 + Handy · v{__version__}"
        self.sidebar_footer.pack_start(label(toolkit, dim=True, caption=True), False, False, 0)
        refresh_btn = Gtk.Button()
        refresh_btn.get_style_context().add_class("flat")
        refresh_btn.get_style_context().add_class("icon-button")
        refresh_btn.set_image(Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.MENU))
        refresh_btn.set_tooltip_text(t(self.language, "refresh"))
        refresh_btn.connect("clicked", lambda *_: self._notify(t(self.language, "done")))
        self.sidebar_footer.pack_start(refresh_btn, False, False, 0)
        self.sidebar.pack_start(self.sidebar_footer, False, False, 0)

        content_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content_area.set_hexpand(True)
        content_area.set_vexpand(True)

        self.infobar = Gtk.InfoBar()
        self.infobar.set_no_show_all(True)
        self.infobar.set_show_close_button(True)
        self.infobar.set_message_type(Gtk.MessageType.INFO)
        self.infobar_label = label("")
        self.infobar.get_content_area().pack_start(self.infobar_label, True, True, 0)
        self.infobar.connect("response", lambda bar, _resp: (bar.set_revealed(False), bar.hide()))
        self.infobar.set_revealed(False)
        self.infobar.hide()
        content_area.pack_start(self.infobar, False, False, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        for key in PAGE_KEYS:
            self.stack.add_named(self._scrolled(self._page(key), fluid=(key == "workspace")), key)
        content_area.pack_start(self.stack, True, True, 0)
        root.pack_start(content_area, True, True, 0)

        self.stack.set_visible_child_name(self.current_page)
        self.show_all()
        self._update_header()
        self._apply_sidebar_mode()

    def _make_nav_button(self, key: str, group: Gtk.RadioButton | None) -> tuple[Gtk.RadioButton, Gtk.Box, Gtk.Label]:
        button = Gtk.RadioButton.new_from_widget(group)
        button.set_mode(False)
        button.get_style_context().add_class("kit-nav-btn")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        nav_img = Gtk.Image.new_from_icon_name(NAV_ICONS[key], Gtk.IconSize.BUTTON)
        nav_img.set_pixel_size(20)
        row.pack_start(nav_img, False, False, 0)
        nav_label = Gtk.Label(label=t(self.language, key), xalign=0)
        nav_label.set_line_wrap(True)
        row.pack_start(nav_label, True, True, 0)
        button.add(row)
        button.set_tooltip_text(t(self.language, key))
        button.get_accessible().set_name(t(self.language, key))
        button.connect("toggled", self._on_navigate, key)
        return button, row, nav_label

    def _update_header(self) -> None:
        title = t(self.language, self.current_page)
        app_title = t(self.language, "app_title")
        self.set_title(f"{app_title} — GTK3")
        if hasattr(self, "header"):
            self.header.set_title(title)
        if hasattr(self, "header_search"):
            self.header_search.set_visible(self.current_page in {"services", "workspace"})

    def _scrolled(self, child: Gtk.Widget, *, fluid: bool = False) -> Gtk.ScrolledWindow:
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        if not fluid and Handy is not None and hasattr(Handy, "Clamp"):
            clamp = Handy.Clamp()
            clamp.set_maximum_size(1680)
            clamp.set_tightening_threshold(1120)
            clamp.add(child)
            scrolled.add(clamp)
        else:
            scrolled.add(child)
        return scrolled

    def _page(self, key: str) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.get_style_context().add_class("kit-content")
        if key == "overview":
            self.overview_stack = Gtk.Stack()
            normal_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            normal_box.pack_start(self._card(t(self.language, "welcome"), t(self.language, "welcome_body")), False, False, 0)
            self.summary_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            self.summary_box.set_homogeneous(True)
            active_count = str(sum(1 for v in self.service_states.values() if v))
            for title_text, value in ((t(self.language, "services"), str(len(SERVICES))), (t(self.language, "active"), active_count), ("GTK", "3.24")):
                self.summary_box.pack_start(self._metric_card(title_text, value), True, True, 0)
            normal_box.pack_start(self.summary_box, False, False, 0)
            self.overview_stack.add_named(normal_box, "normal")
            self.overview_stack.add_named(self._status_page("emblem-synchronizing-symbolic", t(self.language, "loading_title"), t(self.language, "loading_body")), "loading")
            self.overview_stack.add_named(self._status_page("folder-symbolic", t(self.language, "empty_title"), t(self.language, "empty_body")), "empty")
            err_panel = self._status_page("dialog-error-symbolic", t(self.language, "error_title"), t(self.language, "error_body"))
            retry_btn = Gtk.Button(label=t(self.language, "retry"))
            retry_btn.set_halign(Gtk.Align.CENTER)
            retry_btn.get_style_context().add_class("suggested-action")
            retry_btn.connect("clicked", lambda *_: self._set_preview_state("normal"))
            err_panel.pack_start(retry_btn, False, False, 0)
            self.overview_stack.add_named(err_panel, "error")
            self.overview_stack.add_named(self._status_page("object-select-symbolic", t(self.language, "success_title"), t(self.language, "success_body")), "success")
            self.overview_stack.set_visible_child_name(self.preview_state)
            box.pack_start(self.overview_stack, True, True, 0)
        elif key == "settings":
            box.pack_start(self._settings_page(), False, False, 0)
        elif key == "services":
            box.pack_start(self._services_page(), False, False, 0)
        elif key == "workspace":
            box.pack_start(self._workspace_page(), True, True, 0)
        elif key == "compact":
            box.pack_start(self._compact_page(), False, False, 0)
        elif key == "detail":
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class("kit-card")
            self.detail_title_label = label(self.selected_service, section=True)
            card.pack_start(self.detail_title_label, False, False, 0)
            card.pack_start(label(t(self.language, "service_desc"), dim=True), False, False, 0)
            status = label("● " + t(self.language, "active"))
            status.get_style_context().add_class("success")
            card.pack_start(status, False, False, 0)
            box.pack_start(card, False, False, 0)
            back = Gtk.Button(label=t(self.language, "services"))
            back.set_halign(Gtk.Align.START)
            back.connect("clicked", lambda *_: self._go_page("services"))
            box.pack_start(back, False, False, 0)
        elif key == "progress":
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            card.get_style_context().add_class("kit-card")
            card.pack_start(label(t(self.language, "working"), dim=True), False, False, 0)
            self.progress = Gtk.ProgressBar()
            self.progress.set_show_text(True)
            card.pack_start(self.progress, False, False, 0)
            self.progress_status = label("")
            self.progress_status.set_no_show_all(True)
            card.pack_start(self.progress_status, False, False, 0)
            actions = Gtk.Box(spacing=8)
            start = Gtk.Button(label=t(self.language, "start"))
            start.get_style_context().add_class("suggested-action")
            start.connect("clicked", self._start_operation)
            cancel_btn = Gtk.Button(label=t(self.language, "cancel_op"))
            cancel_btn.set_sensitive(False)
            cancel_btn.connect("clicked", self._cancel_operation)
            self.progress_cancel_btn = cancel_btn
            undo = Gtk.Button(label=t(self.language, "undo"))
            undo.connect("clicked", self._undo)
            actions.pack_start(start, False, False, 0)
            actions.pack_start(cancel_btn, False, False, 0)
            actions.pack_start(undo, False, False, 0)
            card.pack_start(actions, False, False, 0)
            box.pack_start(card, False, False, 0)
        elif key == "empty":
            box.pack_start(
                empty_state(
                    t(self.language, "empty_title"),
                    t(self.language, "empty_body"),
                    icon_name="folder-symbolic",
                    action_label=t(self.language, "services"),
                    on_action=lambda: self._go_page("services"),
                ),
                True,
                True,
                0,
            )
        elif key == "error":
            banners = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            for role, msg_key in (
                ("error", "status_error_msg"),
                ("warning", "status_warning_msg"),
                ("success", "status_success_msg"),
                ("info", "status_info_msg"),
            ):
                banners.pack_start(
                    inline_banner(
                        t(self.language, msg_key),
                        role=role,
                        language=self.language,
                        action_label=t(self.language, "retry") if role == "error" else "",
                        on_action=(lambda: self._notify(t(self.language, "done"))) if role == "error" else None,
                        dismiss_label=("Kapat" if self.language == "tr" else "Dismiss") if role == "info" else "",
                    ),
                    False,
                    False,
                    0,
                )
            banners.pack_start(status_label(t(self.language, "inline_error_body"), role="warning", language=self.language), False, False, 4)
            box.pack_start(banners, False, False, 0)
        else:
            card = self._card(t(self.language, "confirm_title"), t(self.language, "confirm_body"))
            button = Gtk.Button(label=t(self.language, "confirm"))
            button.set_halign(Gtk.Align.START)
            button.set_margin_top(6)
            button.get_style_context().add_class("destructive-action")
            button.connect("clicked", self._confirm)
            card.pack_start(button, False, False, 0)
            box.pack_start(card, False, False, 0)
        return box

    def _workspace_page(self) -> Gtk.Box:
        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        wrapper.pack_start(label(t(self.language, "workspace_desc"), dim=True), False, False, 0)
        actions = Gtk.Box(spacing=8)
        preview = Gtk.Button(label=t(self.language, "sync_preview"))
        preview.get_style_context().add_class("suggested-action")
        preview.connect("clicked", lambda *_: self._notify(t(self.language, "done")))
        copy_btn = Gtk.Button(label=t(self.language, "copy_action"))
        copy_btn.connect("clicked", lambda *_: self._notify(t(self.language, "working")))
        actions.pack_start(preview, False, False, 0)
        actions.pack_start(copy_btn, False, False, 0)
        wrapper.pack_start(actions, False, False, 0)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)
        paned.pack1(self._pane_card(t(self.language, "local_pane"), SAMPLE_LOCAL_ENTRIES), True, True)
        paned.pack2(self._pane_card(t(self.language, "remote_pane"), SAMPLE_REMOTE_ENTRIES), True, True)
        wrapper.pack_start(paned, True, True, 0)
        return wrapper

    def _pane_card(self, heading: str, entries: tuple) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("kit-card")
        card.pack_start(label(heading, section=True), False, False, 0)
        for entry in entries:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.pack_start(Gtk.Image.new_from_icon_name(entry.icon, Gtk.IconSize.BUTTON), False, False, 0)
            txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            txt.pack_start(label(entry.name), False, False, 0)
            txt.pack_start(label(entry.meta, dim=True, caption=True), False, False, 0)
            row.pack_start(txt, True, True, 0)
            card.pack_start(row, False, False, 0)
        return card

    def _compact_page(self) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.get_style_context().add_class("kit-card")
        card.pack_start(label(t(self.language, "compact_title"), section=True), False, False, 0)
        card.pack_start(label(t(self.language, "compact_subtitle"), dim=True), False, False, 0)
        entry = Gtk.Entry()
        entry.set_text("zorin-profile")
        validation_lbl = label(t(self.language, "profile_valid"))
        validation_lbl.get_style_context().add_class("success")
        apply_btn = Gtk.Button(label=t(self.language, "apply_action"))
        apply_btn.set_halign(Gtk.Align.START)
        apply_btn.get_style_context().add_class("suggested-action")
        apply_btn.connect("clicked", lambda *_: self._notify(f"{entry.get_text().strip()}: {t(self.language, 'done')}"))

        def on_changed(w: Gtk.Entry) -> None:
            ok = bool(_VALID_NAME.fullmatch(w.get_text().strip()))
            apply_btn.set_sensitive(ok)
            validation_lbl.set_text(t(self.language, "profile_valid" if ok else "profile_invalid"))
            ctx = validation_lbl.get_style_context()
            ctx.remove_class("success")
            ctx.remove_class("kit-error")
            ctx.add_class("success" if ok else "kit-error")

        entry.connect("changed", on_changed)
        card.pack_start(entry, False, False, 0)
        card.pack_start(validation_lbl, False, False, 0)
        card.pack_start(apply_btn, False, False, 0)
        return card

    def _services_page(self) -> Gtk.Box:
        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        chip_group: Gtk.RadioButton | None = None
        for filter_key, label_key in (("all", "filter_all"), ("active", "filter_active"), ("inactive", "filter_inactive")):
            btn = Gtk.RadioButton.new_from_widget(chip_group)
            btn.set_mode(False)
            btn.set_label(t(self.language, label_key))
            btn.get_style_context().add_class("filter-chip")
            chip_group = chip_group or btn
            if filter_key == self.service_filter:
                btn.set_active(True)
            btn.connect("toggled", self._on_filter_toggled, filter_key)
            chips.pack_start(btn, False, False, 0)
        wrapper.pack_start(chips, False, False, 0)

        self.services_count_label = label("", dim=True, caption=True)
        wrapper.pack_start(self.services_count_label, False, False, 0)

        self.services_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        wrapper.pack_start(self.services_list_box, False, False, 0)
        self._refresh_services_list()
        return wrapper

    def _refresh_services_list(self) -> None:
        if not hasattr(self, "services_list_box"):
            return
        for child in self.services_list_box.get_children():
            self.services_list_box.remove(child)
        query = self.service_search.strip().lower()
        shown = 0
        for service in SERVICES:
            is_active = self.service_states[service.name]
            if self.service_filter == "active" and not is_active:
                continue
            if self.service_filter == "inactive" and is_active:
                continue
            if query and query not in service.name.lower():
                continue
            shown += 1
            self.services_list_box.pack_start(self._service_row(service.name, service.icon, is_active), False, False, 0)
        self.services_count_label.set_text(
            t(self.language, "showing_count").format(shown=shown, total=len(SERVICES))
        )
        self.services_list_box.show_all()

    def _on_filter_toggled(self, button: Gtk.RadioButton, filter_key: str) -> None:
        if button.get_active():
            self.service_filter = filter_key
            self._refresh_services_list()

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self.service_search = entry.get_text()
        self._refresh_services_list()

    def _card(self, title_text: str, body_text: str) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("kit-card")
        card.pack_start(label(title_text, section=True), False, False, 0)
        card.pack_start(label(body_text, dim=True), False, False, 0)
        return card

    def _metric_card(self, title_text: str, value_text: str) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("kit-card")
        card.pack_start(label(title_text, dim=True, caption=True), False, False, 0)
        card.pack_start(label(value_text, title=True), False, False, 0)
        return card

    def _service_row(self, name: str, icon_name: str, active: bool) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        card.get_style_context().add_class("kit-card")
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DND)
        icon.set_valign(Gtk.Align.CENTER)
        card.pack_start(icon, False, False, 0)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_row.pack_start(label(name, section=True), False, False, 0)
        badge = Gtk.Label(label=t(self.language, "active" if active else "inactive"))
        badge.get_style_context().add_class("kit-badge-success" if active else "kit-badge-muted")
        badge.set_valign(Gtk.Align.CENTER)
        title_row.pack_start(badge, False, False, 0)
        text_box.pack_start(title_row, False, False, 0)
        text_box.pack_start(label(t(self.language, "service_desc"), dim=True), False, False, 0)
        card.pack_start(text_box, True, True, 0)

        switch = Gtk.Switch()
        switch.set_active(active)
        switch.set_valign(Gtk.Align.CENTER)
        switch.connect("state-set", self._on_service_toggled, name)
        card.pack_end(switch, False, False, 0)

        action = Gtk.Button(label=t(self.language, "open"))
        action.set_valign(Gtk.Align.CENTER)
        action.connect("clicked", lambda _button, service_name=name: self._show_detail(service_name))
        card.pack_end(action, False, False, 0)
        return card

    def _on_service_toggled(self, _switch: Gtk.Switch, state: bool, name: str) -> bool:
        self.service_states[name] = state
        active_count = sum(1 for v in self.service_states.values() if v)
        self.header_active_btn.set_label(str(active_count))
        GLib.idle_add(self._refresh_services_list)
        return False

    def _status_page(self, icon_name: str, title_text: str, body_text: str) -> Gtk.Box:
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        panel.set_valign(Gtk.Align.CENTER)
        panel.set_halign(Gtk.Align.CENTER)
        panel.set_margin_top(32)
        panel.set_margin_bottom(32)
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
        panel.pack_start(icon, False, False, 0)
        panel.pack_start(label(title_text, title=True), False, False, 0)
        body = label(body_text, dim=True)
        body.set_max_width_chars(55)
        body.set_justify(Gtk.Justification.CENTER)
        panel.pack_start(body, False, False, 0)
        return panel

    def _settings_page(self) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.get_style_context().add_class("kit-card")
        combo_group = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        scale_values = (
            ("0.9", "%90" if self.language == "tr" else "90%"),
            ("1.0", "%100" if self.language == "tr" else "100%"),
            ("1.1", "%110" if self.language == "tr" else "110%"),
            ("1.25", "%125" if self.language == "tr" else "125%"),
        )
        state_values = tuple((s, t(self.language, f"state_{s}")) for s in STATE_KEYS)
        for title_text, values, active, callback in (
            (t(self.language, "theme"), (("system", t(self.language, "theme_system")), ("light", t(self.language, "theme_light")), ("dark", t(self.language, "theme_dark"))), self.theme, self._theme_changed),
            (t(self.language, "brand"), (("default", "Default"), ("sourcedock", "SourceDock"), ("desktop-studio", "Desktop Studio"), ("zclone", "ZClone")), self.brand, self._brand_changed),
            (t(self.language, "language"), (("tr", "Türkçe"), ("en", "English")), self.language, self._language_changed),
            (t(self.language, "text_scale"), scale_values, str(self.scale), self._scale_changed),
            (t(self.language, "preview_state"), state_values, self.preview_state, self._state_changed),
        ):
            row = Gtk.Box(spacing=12)
            lbl = label(title_text)
            lbl.set_valign(Gtk.Align.CENTER)
            row.pack_start(lbl, True, True, 0)
            combo = Gtk.ComboBoxText()
            combo.set_valign(Gtk.Align.CENTER)
            combo_group.add_widget(combo)
            for value, text_value in values:
                combo.append(value, text_value)
            combo.set_active_id(active)
            combo.connect("changed", callback)
            if callback == self._scale_changed:
                self.scale_combo = combo
            row.pack_end(combo, False, False, 0)
            card.pack_start(row, False, False, 0)
        return card

    def _on_navigate(self, button: Gtk.ToggleButton, key: str) -> None:
        if button.get_active() and hasattr(self, "stack"):
            self.current_page = key
            self.stack.set_visible_child_name(key)
            self._update_header()

    def _go_page(self, key: str) -> None:
        self.current_page = key
        if key in self.nav_buttons:
            self.nav_buttons[key].set_active(True)
        self._update_header()

    def _show_detail(self, name: str) -> None:
        self.selected_service = name
        if hasattr(self, "detail_title_label"):
            self.detail_title_label.set_text(name)
        self._go_page("detail")

    def _start_operation(self, _button: Gtk.Button) -> None:
        if self.progress_source:
            GLib.source_remove(self.progress_source)
        self.progress_value = 0.0
        self.progress.set_fraction(0.0)
        self.progress.set_text("0%")
        self.progress_status.set_text(t(self.language, "working"))
        self.progress_status.get_style_context().remove_class("kit-error")
        self.progress_status.set_visible(True)
        self.progress_cancel_btn.set_sensitive(True)
        self.progress_source = GLib.timeout_add(160, self._operation_tick)

    def _cancel_operation(self, _button: Gtk.Button) -> None:
        if self.progress_source:
            GLib.source_remove(self.progress_source)
            self.progress_source = 0
        self.progress_cancel_btn.set_sensitive(False)
        self.progress_status.set_text(t(self.language, "cancelled_msg"))
        self.progress_status.set_visible(True)

    def _operation_tick(self) -> bool:
        self.progress_value += 0.1
        self.progress.set_fraction(min(self.progress_value, 1.0))
        self.progress.set_text(f"{int(self.progress_value * 100)}%")
        if self.progress_value >= 0.7:
            self.progress_cancel_btn.set_sensitive(False)
            self.progress_status.set_text(t(self.language, "failed"))
            self.progress_status.get_style_context().add_class("kit-error")
            self.progress_source = 0
            return False
        return True

    def _undo(self, _button: Gtk.Button) -> None:
        self._notify(t(self.language, "undone"))

    def _notify(self, message: str) -> None:
        self.infobar_label.set_text(message)
        self.infobar.show_all()
        self.infobar.set_revealed(True)

    def _confirm(self, _button: Gtk.Button) -> None:
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE, text=t(self.language, "confirm_title"))
        dialog.get_style_context().add_class("kit-window")
        dialog.format_secondary_text(t(self.language, "confirm_body"))
        dialog.add_button(t(self.language, "cancel"), Gtk.ResponseType.CANCEL)
        confirm_btn = dialog.add_button(t(self.language, "continue"), Gtk.ResponseType.OK)
        confirm_btn.get_style_context().add_class("destructive-action")
        dialog.connect("response", lambda widget, response: (widget.destroy(), self._notify(t(self.language, "done")) if response == Gtk.ResponseType.OK else None))
        dialog.show_all()

    def _theme_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.theme = combo.get_active_id() or "system"
        self._apply_theme()

    def _brand_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.brand = combo.get_active_id() or "default"
        self._apply_theme()

    def _language_changed(self, combo: Gtk.ComboBoxText) -> None:
        new_language = combo.get_active_id() or "en"
        if new_language != self.language:
            self.language = new_language
            self._build()
            self._apply_theme()

    def _scale_changed(self, combo: Gtk.ComboBoxText) -> None:
        try:
            self.scale = float(combo.get_active_id() or "1.0")
        except ValueError:
            self.scale = 1.0
        self._apply_theme()

    def set_scale(self, scale: float) -> None:
        options = (0.9, 1.0, 1.1, 1.25)
        self.scale = scale if scale in options else 1.0
        if hasattr(self, "scale_combo"):
            target_id = str(self.scale)
            if self.scale_combo.get_active_id() != target_id:
                self.scale_combo.set_active_id(target_id)
        self._apply_theme()

    def _state_changed(self, combo: Gtk.ComboBoxText) -> None:
        self._set_preview_state(combo.get_active_id() or "normal")

    def _set_preview_state(self, state: str) -> None:
        self.preview_state = state if state in STATE_KEYS else "normal"
        if hasattr(self, "overview_stack"):
            self.overview_stack.set_visible_child_name(self.preview_state)

    def _toggle_sidebar(self, _button: Gtk.Button | None) -> None:
        if not self.narrow_window:
            self._user_sidebar_collapsed = not self._user_sidebar_collapsed
        self._apply_sidebar_mode()

    def _apply_sidebar_mode(self) -> None:
        compact = self.sidebar_collapsed
        self.sidebar.set_size_request(72 if compact else 240, -1)
        self.sidebar_footer.set_visible(not compact)
        for item in self.nav_labels:
            item.set_visible(not compact)
        for row in self.nav_rows:
            row.set_spacing(0 if compact else 10)
            row.set_halign(Gtk.Align.CENTER if compact else Gtk.Align.FILL)

    def _apply_theme(self) -> None:
        mode = "dark" if (self.theme == "dark" or (self.theme == "system" and _detect_system_dark())) else "light"
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", mode == "dark")
        screen = Gdk.Screen.get_default()
        if screen is not None:
            screen_settings = Gtk.Settings.get_for_screen(screen)
            if screen_settings is not None:
                screen_settings.set_property("gtk-application-prefer-dark-theme", mode == "dark")
        provider = Gtk.CssProvider()
        provider.load_from_data(build_css(self.brand, mode, self.scale).encode())
        if screen is not None:
            if self._provider is not None:
                Gtk.StyleContext.remove_provider_for_screen(screen, self._provider)
            Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._provider = provider

    def _on_size_allocate(self, _widget: Gtk.Widget, allocation: Gdk.Rectangle) -> None:
        self.narrow_window = allocation.width <= 820
        self._apply_sidebar_mode()
        if hasattr(self, "summary_box"):
            self.summary_box.set_orientation(
                Gtk.Orientation.VERTICAL if allocation.width <= 620 else Gtk.Orientation.HORIZONTAL
            )


class DemoApplication(Gtk.Application):
    def __init__(self, *, language: str, brand: str, theme: str, size: tuple[int, int], state: str = "normal", scale: float = 1.0):
        super().__init__(
            application_id="dev.zorin.UiKit.Gtk3Demo",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.options = (language, brand, theme, size, state, scale)

    def do_activate(self) -> None:
        window = self.get_active_window()
        if window is None:
            window = DemoWindow(
                self,
                language=self.options[0],
                brand=self.options[1],
                theme=self.options[2],
                size=self.options[3],
                state=self.options[4],
                scale=self.options[5],
            )
        window.present()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--language", choices=("tr", "en"), default="tr")
    parser.add_argument("--brand", choices=("default", "sourcedock", "desktop-studio", "zclone"), default="sourcedock")
    parser.add_argument("--theme", choices=("system", "light", "dark"), default="system")
    parser.add_argument("--state", choices=STATE_KEYS, default="normal")
    parser.add_argument("--scale", type=float, choices=(0.9, 1.0, 1.1, 1.25), default=1.0)
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=768)
    args, gtk_args = parser.parse_known_args(argv)
    if Handy is not None:
        Handy.init()
    return DemoApplication(
        language=args.language,
        brand=args.brand,
        theme=args.theme,
        size=(args.width, args.height),
        state=args.state,
        scale=args.scale,
    ).run(gtk_args)


if __name__ == "__main__":
    raise SystemExit(main())
