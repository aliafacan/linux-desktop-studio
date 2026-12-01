"""Composable GTK3 building blocks for incremental app adoption (no GTK4/Adw imports)."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from zorin_ui.core.status import STATUS_ICONS, normalize_status_role, status_role_label


def resolve_symbolic_icon(icon_name: str, fallback: str = "dialog-information-symbolic") -> str:
    """Return `icon_name` if present in the active GTK3 icon theme, otherwise `fallback`."""
    screen = Gdk.Screen.get_default()
    if screen is not None:
        theme = Gtk.IconTheme.get_for_screen(screen)
        if theme.has_icon(icon_name):
            return icon_name
        if theme.has_icon(fallback):
            return fallback
    return fallback


class PageHeaderBox(Gtk.Box):
    """Reusable GTK3 page header container exposing title, subtitle and optional hint labels."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        *,
        centered: bool = False,
        compact: bool = False,
        hint: str = "",
        actions: Gtk.Widget | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0 if compact else 4)
        self._compact = compact
        self.get_style_context().add_class("page-header")
        self.get_style_context().add_class("kit-page-header")
        if compact:
            self.get_style_context().add_class("kit-page-header-compact")

        xalign = 0.5 if centered else 0.0
        justify = Gtk.Justification.CENTER if centered else Gtk.Justification.LEFT

        self.title_label = Gtk.Label()
        self.title_label.set_xalign(xalign)
        self.title_label.set_justify(justify)
        self.title_label.set_line_wrap(True)
        self.title_label.get_style_context().add_class(
            "kit-page-title-compact" if compact else "page-title"
        )
        self.pack_start(self.title_label, False, False, 0)

        self.subtitle_label = Gtk.Label()
        self.subtitle_label.set_xalign(xalign)
        self.subtitle_label.set_justify(justify)
        self.subtitle_label.set_line_wrap(True)
        if not compact:
            self.subtitle_label.get_style_context().add_class("page-subtitle")
        self.subtitle_label.get_style_context().add_class("dim-label")
        self.pack_start(self.subtitle_label, False, False, 0)

        self.hint_label: Gtk.Label | None = None
        if hint or centered:
            self.hint_label = Gtk.Label()
            self.hint_label.set_xalign(xalign)
            self.hint_label.set_justify(justify)
            self.hint_label.set_line_wrap(True)
            self.hint_label.get_style_context().add_class("dim-label")
            self.hint_label.set_no_show_all(True)
            self.pack_start(self.hint_label, False, False, 0)

        if actions is not None:
            actions.get_style_context().add_class("page-header-actions")
            actions.get_style_context().add_class("kit-page-header-actions")
            self.pack_start(actions, False, False, 4)

        self.set_texts(title, subtitle, hint=hint)

    def set_texts(self, title: str, subtitle: str = "", *, hint: str = "") -> None:
        """Update header text safely with markup escaping."""
        if title:
            if self._compact:
                self.title_label.set_markup(
                    f'<span weight="bold">{GLib.markup_escape_text(title)}</span>'
                )
            else:
                self.title_label.set_markup(
                    f'<span size="large" weight="bold">{GLib.markup_escape_text(title)}</span>'
                )
            self.title_label.show()
        else:
            self.title_label.set_text("")

        self.subtitle_label.set_text(subtitle or "")
        if self._compact:
            self.subtitle_label.set_visible(bool(subtitle))
        else:
            self.subtitle_label.set_visible(bool(subtitle) or subtitle == "")

        if self.hint_label is not None:
            self.hint_label.set_text(hint or "")
            self.hint_label.set_visible(bool(hint))


def page_header(
    title: str = "",
    subtitle: str = "",
    *,
    centered: bool = False,
    compact: bool = False,
    hint: str = "",
    actions: Gtk.Widget | None = None,
) -> PageHeaderBox:
    """Create a reusable GTK3 page header box."""
    return PageHeaderBox(title, subtitle, centered=centered, compact=compact, hint=hint, actions=actions)


def info_row(
    title: str,
    subtitle: str = "",
    *,
    icon_name: str = "dialog-information-symbolic",
    css_class: str | None = "kit-card",
) -> Gtk.Box:
    """Create a GTK3 informational row with a theme-verified symbolic icon."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    row.get_style_context().add_class("kit-info-row")
    if css_class:
        row.get_style_context().add_class(css_class)

    icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.LARGE_TOOLBAR)
    icon.set_valign(Gtk.Align.CENTER)
    row.pack_start(icon, False, False, 0)

    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    title_lbl = Gtk.Label(label=title)
    title_lbl.set_xalign(0.0)
    title_lbl.set_line_wrap(True)
    text_box.pack_start(title_lbl, False, False, 0)

    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle)
        sub_lbl.set_xalign(0.0)
        sub_lbl.set_line_wrap(True)
        sub_lbl.get_style_context().add_class("dim-label")
        text_box.pack_start(sub_lbl, False, False, 0)

    row.pack_start(text_box, True, True, 0)
    return row


def set_status_label(
    label: Gtk.Label,
    message: str,
    *,
    role: str = "info",
    language: str = "tr",
) -> None:
    """Update a GTK3 status label text, semantic CSS role and accessible name."""
    resolved = normalize_status_role(role)
    ctx = label.get_style_context()
    for candidate in ("info", "success", "warning", "error"):
        ctx.remove_class(f"kit-status-{candidate}")
    ctx.add_class("kit-status-label")
    ctx.add_class(f"kit-status-{resolved}")
    label.set_text(message)
    prefix = status_role_label(resolved, language)
    accessible_text = f"{prefix}: {message}" if message else ""
    atk = label.get_accessible()
    if atk is not None:
        atk.set_name(accessible_text)


def status_label(
    message: str = "",
    *,
    role: str = "info",
    language: str = "tr",
    wrapped: bool = True,
) -> Gtk.Label:
    """Create a lightweight GTK3 status label with semantic styling and accessible naming."""
    label = Gtk.Label(label="")
    label.set_xalign(0.0)
    label.set_line_wrap(wrapped)
    set_status_label(label, message, role=role, language=language)
    return label


def inline_banner(
    message: str,
    *,
    role: str = "info",
    title: str = "",
    language: str = "tr",
    action_label: str = "",
    on_action: Callable[[], None] | None = None,
    dismiss_label: str = "",
    on_dismiss: Callable[[], None] | None = None,
) -> Gtk.Box:
    """Create a lightweight GTK3 inline status banner supporting info/success/warning/error."""
    resolved = normalize_status_role(role)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    ctx = box.get_style_context()
    ctx.add_class("kit-inline-banner")
    ctx.add_class(f"kit-status-{resolved}")

    icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(STATUS_ICONS[resolved]), Gtk.IconSize.LARGE_TOOLBAR)
    icon.get_style_context().add_class("kit-status-icon")
    icon.set_valign(Gtk.Align.CENTER)
    box.pack_start(icon, False, False, 0)

    text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    if title:
        title_lbl = Gtk.Label()
        title_lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        title_lbl.set_xalign(0.0)
        title_lbl.set_line_wrap(True)
        text_box.pack_start(title_lbl, False, False, 0)
    body_lbl = Gtk.Label(label=message)
    body_lbl.set_xalign(0.0)
    body_lbl.set_line_wrap(True)
    if title:
        body_lbl.get_style_context().add_class("dim-label")
    text_box.pack_start(body_lbl, False, False, 0)
    box.pack_start(text_box, True, True, 0)

    if action_label:
        action_btn = Gtk.Button(label=action_label)
        action_btn.set_valign(Gtk.Align.CENTER)
        if on_action is not None:
            action_btn.connect("clicked", lambda _b: on_action())
        box.pack_start(action_btn, False, False, 0)

    if dismiss_label or on_dismiss is not None:
        dismiss_text = dismiss_label or ("Kapat" if language == "tr" else "Dismiss")
        dismiss_btn = Gtk.Button()
        dismiss_btn.set_valign(Gtk.Align.CENTER)
        dismiss_btn.get_style_context().add_class("flat")
        dismiss_btn.get_style_context().add_class("icon-button")
        dismiss_btn.set_image(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
        dismiss_btn.set_tooltip_text(dismiss_text)
        atk_btn = dismiss_btn.get_accessible()
        if atk_btn is not None:
            atk_btn.set_name(dismiss_text)

        def _handle_dismiss(_btn: Gtk.Button) -> None:
            box.hide()
            if on_dismiss is not None:
                on_dismiss()

        dismiss_btn.connect("clicked", _handle_dismiss)
        box.pack_start(dismiss_btn, False, False, 0)

    prefix = status_role_label(resolved, language)
    summary = f"{prefix}: {title} — {message}" if title else f"{prefix}: {message}"
    atk_box = box.get_accessible()
    if atk_box is not None:
        atk_box.set_name(summary)
    return box


def empty_state(
    title: str,
    subtitle: str = "",
    *,
    icon_name: str = "folder-symbolic",
    action_label: str = "",
    on_action: Callable[[], None] | None = None,
) -> Gtk.Box:
    """Create a centered GTK3 empty/status view with optional suggested action button."""
    panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    panel.get_style_context().add_class("kit-empty-state")
    panel.set_valign(Gtk.Align.CENTER)
    panel.set_halign(Gtk.Align.CENTER)
    panel.set_margin_top(24)
    panel.set_margin_bottom(24)

    icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
    panel.pack_start(icon, False, False, 0)

    title_lbl = Gtk.Label(label=title)
    title_lbl.get_style_context().add_class("kit-title")
    title_lbl.set_justify(Gtk.Justification.CENTER)
    title_lbl.set_line_wrap(True)
    panel.pack_start(title_lbl, False, False, 0)

    if subtitle:
        sub_lbl = Gtk.Label(label=subtitle)
        sub_lbl.get_style_context().add_class("dim-label")
        sub_lbl.set_justify(Gtk.Justification.CENTER)
        sub_lbl.set_line_wrap(True)
        sub_lbl.set_max_width_chars(55)
        panel.pack_start(sub_lbl, False, False, 0)

    if action_label:
        button = Gtk.Button(label=action_label)
        button.set_halign(Gtk.Align.CENTER)
        button.get_style_context().add_class("suggested-action")
        if on_action is not None:
            button.connect("clicked", lambda _b: on_action())
        panel.pack_start(button, False, False, 4)

    return panel
