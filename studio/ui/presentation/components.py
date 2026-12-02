"""Substantial, reusable GTK3 presentation widgets used by Desktop Studio."""

from __future__ import annotations

from datetime import datetime
import math
from statistics import median
from typing import Callable, Iterable

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango  # type: ignore

from zorin_ui.gtk3.components import resolve_symbolic_icon


def _class(widget: Gtk.Widget, *classes: str) -> Gtk.Widget:
    context = widget.get_style_context()
    for name in classes:
        context.add_class(name)
    return widget


def _label(text: str, role: str = "") -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0, yalign=0.5)
    label.set_line_wrap(True)
    if role:
        _class(label, role)
    return label


class StudioPageHeader(Gtk.Box):
    """Horizontal page heading with a wrapping action region and live text updates."""
    def __init__(self, title: str = "", subtitle: str = "", actions: Iterable[Gtk.Widget] = ()) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        _class(self, "ds-page-header")
        self.title_label = _label(title, "ds-page-title")
        self.title_label.set_line_wrap(False)
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.title_label.set_max_width_chars(64)
        self.subtitle_label = _label(subtitle, "ds-secondary-text")
        # A single ellipsized subtitle keeps the shell's natural height bounded
        # when GTK queries the header with an unconstrained width.
        self.subtitle_label.set_line_wrap(False)
        self.subtitle_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.subtitle_label.set_max_width_chars(96)
        self.text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.text_box.pack_start(self.title_label, False, False, 0)
        self.text_box.pack_start(self.subtitle_label, False, False, 0)
        self.pack_start(self.text_box, True, True, 0)
        self.action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.action_box.set_halign(Gtk.Align.END)
        self.action_box.set_valign(Gtk.Align.CENTER)
        self.pack_end(self.action_box, False, False, 0)
        self._compact_labels: dict[Gtk.Widget, str] = {}
        self._compact_nested_labels: dict[Gtk.Button, str] = {}
        self._compact_generated_images: set[Gtk.Button] = set()
        self.stack_actions_on_narrow = False
        self.connect("size-allocate", self._resize_header)
        self.set_actions(actions)

    def _header_buttons(self) -> list[Gtk.Button]:
        """Return buttons inside direct or composed action toolbars."""
        found: list[Gtk.Button] = []
        def walk(widget: Gtk.Widget) -> None:
            if isinstance(widget, Gtk.Button):
                found.append(widget)
                return
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    walk(child)
        for child in self.action_box.get_children():
            walk(child)
        return found

    @staticmethod
    def _compact_icon(label: str) -> str:
        text = label.casefold()
        if any(word in text for word in ("refresh", "yenile", "rescan", "tara")):
            return "view-refresh-symbolic"
        if any(word in text for word in ("save", "kaydet", "export", "dışa")):
            return "document-save-symbolic"
        if any(word in text for word in ("import", "içe")):
            return "document-open-symbolic"
        if any(word in text for word in ("rollback", "geri")):
            return "edit-undo-symbolic"
        if any(word in text for word in ("new", "yeni")):
            return "list-add-symbolic"
        return "open-menu-symbolic"

    @staticmethod
    def _compact_text(label: str) -> str:
        text = label.casefold()
        if any(word in text for word in ("refresh", "yenile", "rescan", "tara")):
            return "↻"
        if any(word in text for word in ("save", "kaydet")):
            return "Save"
        if any(word in text for word in ("export", "dışa")):
            return "Export"
        if any(word in text for word in ("import", "içe")):
            return "Import"
        if any(word in text for word in ("rollback", "geri")):
            return "Undo"
        if any(word in text for word in ("new", "yeni")):
            return "New"
        return label[:10]

    def _resize_header(self, _widget, allocation) -> None:
        actions = self.action_box.get_children()
        nested_buttons = self._header_buttons()
        compact_single = allocation.width < 640 and len(actions) == 1 and not nested_buttons
        stacked = allocation.width < 640 and (self.stack_actions_on_narrow or len(actions) > 1 or bool(nested_buttons))
        orientation = Gtk.Orientation.VERTICAL if stacked else Gtk.Orientation.HORIZONTAL
        if self.get_orientation() != orientation:
            self.set_orientation(orientation)
        self.action_box.set_halign(Gtk.Align.START if stacked else Gtk.Align.END)
        self.action_box.set_valign(Gtk.Align.CENTER)
        for action, label in self._compact_labels.items():
            if action in actions and isinstance(action, Gtk.Button):
                wanted = "" if compact_single else label
                if action.get_label() != wanted:
                    action.set_label(wanted)
                action.set_tooltip_text(label)
                action.get_accessible().set_name(label)

    def set_compact_action_text(self, action: Gtk.Button, label: str) -> None:
        self._compact_labels[action] = label
        self._resize_header(self, self.get_allocation())

    def set_stack_actions_on_narrow(self, enabled: bool = True) -> None:
        self.stack_actions_on_narrow = enabled
        self._resize_header(self, self.get_allocation())

    def set_texts(self, title: str, subtitle: str = "", **kwargs) -> None:
        self.title_label.set_text(title)
        self.subtitle_label.set_text(subtitle)
        self.subtitle_label.set_visible(bool(subtitle))

    def set_actions(self, actions: Iterable[Gtk.Widget]) -> None:
        for child in self.action_box.get_children():
            self.action_box.remove(child)
        # Legacy callers pass a pre-composed toolbar Gtk.Box; treat it as one
        # action container instead of iterating its already-parented children.
        action_items = [actions] if isinstance(actions, Gtk.Widget) else list(actions)
        for action in action_items:
            action.set_halign(Gtk.Align.START)
            self.action_box.pack_start(action, False, False, 0)
        self._compact_labels = {action: label for action, label in self._compact_labels.items()
                                if action in self.action_box.get_children()}


class MetricCard(Gtk.Box):
    def __init__(self, title: str, icon_name: str, value: str = "—", detail: str = "", show_progress: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        _class(self, "ds-metric-card")
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(22)
        _class(icon, "ds-icon")
        self.title_label = _label(title, "ds-card-title")
        header.pack_start(icon, False, False, 0)
        header.pack_start(self.title_label, True, True, 0)
        self.value_label = _label(value, "ds-metric-value")
        self.value_label.get_accessible().set_name(f"{title}: {value}")
        self.progress = Gtk.ProgressBar()
        self.progress.set_no_show_all(True)
        self.progress.set_visible(show_progress)
        self.detail_label = _label(detail, "ds-secondary-text")
        self.detail_label.set_no_show_all(True)
        self.detail_label.set_visible(bool(detail))
        for child in (header, self.value_label, self.progress, self.detail_label):
            self.pack_start(child, False, False, 0)

    def update(self, value: str, detail: str = "", fraction: float | None = None) -> None:
        self.value_label.set_text(value)
        self.value_label.get_accessible().set_name(f"{self.title_label.get_text()}: {value}")
        self.detail_label.set_text(detail)
        self.detail_label.set_visible(bool(detail))
        if fraction is None:
            self.progress.hide()
        else:
            self.progress.set_fraction(max(0.0, min(1.0, fraction)))
            self.progress.get_accessible().set_name(self.title_label.get_text())
            self.progress.show()


class HardwareCard(Gtk.Box):
    """Device-oriented card with prominent identity and a compact fact grid."""
    def __init__(self, title: str, icon_name: str, primary: str = "", subtitle: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        _class(self, "ds-metric-card")
        heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(24)
        _class(icon, "ds-icon")
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.title_label = _label(title, "ds-card-title")
        # Hardware identities are descriptive text, not numerical metrics.
        # Keep model names readable without promoting them to the 27pt metric role.
        self.primary_label = _label(primary, "ds-hardware-value")
        self.primary_label.set_line_wrap(True)
        self.primary_label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.primary_label.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.subtitle_label = _label(subtitle, "ds-secondary-text")
        self.subtitle_label.set_no_show_all(True)
        self.subtitle_label.set_visible(bool(subtitle))
        for child in (self.title_label, self.primary_label, self.subtitle_label):
            labels.pack_start(child, False, False, 0)
        heading.pack_start(icon, False, False, 0)
        heading.pack_start(labels, True, True, 0)
        self.pack_start(heading, False, False, 0)
        self.facts = Gtk.Grid(column_spacing=18, row_spacing=10)
        self.facts.set_column_homogeneous(True)
        self.facts.set_hexpand(True)
        self.pack_start(self.facts, False, False, 0)
        self._fact_count = 0

    def add_fact(self, label: str, value: str, icon_name: str = "") -> None:
        row, col = divmod(self._fact_count, 2)
        caption = _label(label, "ds-secondary-text")
        value_widget = _label(value, "ds-hardware-value")
        value_widget.set_selectable(True)
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        group.set_hexpand(True)
        group.pack_start(caption, False, False, 0)
        group.pack_start(value_widget, False, False, 0)
        self.facts.attach(group, col, row, 1, 1)
        self._fact_count += 1


class ActionTile(Gtk.Button):
    def __init__(self, title: str, detail: str, icon_name: str, callback: Callable[[], None] | None = None) -> None:
        super().__init__()
        _class(self, "ds-action-tile")
        self.set_relief(Gtk.ReliefStyle.NONE)
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        content.set_margin_start(12)
        content.set_margin_end(12)
        content.set_margin_top(4)
        content.set_margin_bottom(4)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(20)
        _class(icon, "ds-icon")
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.title_label = _label(title, "ds-card-title")
        self.detail_label = _label(detail, "ds-secondary-text")
        self.detail_label.set_visible(bool(detail))
        labels.pack_start(self.title_label, False, False, 0)
        labels.pack_start(self.detail_label, False, False, 0)
        content.pack_start(icon, False, False, 0)
        content.pack_start(labels, True, True, 0)
        content.pack_end(Gtk.Image.new_from_icon_name("go-next-symbolic", Gtk.IconSize.MENU), False, False, 0)
        self.add(content)
        if callback:
            self.connect("clicked", lambda _button: callback())

    def set_texts(self, title: str, detail: str = "") -> None:
        self.title_label.set_text(title)
        self.detail_label.set_text(detail)
        self.detail_label.set_visible(bool(detail))
        self.get_accessible().set_name(title)


class StatusRow(Gtk.Box):
    def __init__(self, title: str, detail: str, status: str = "info", icon_name: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon_name = icon_name or {"success": "emblem-ok-symbolic", "warning": "dialog-warning-symbolic",
                                 "danger": "dialog-error-symbolic"}.get(status, "dialog-information-symbolic")
        indicator = StatusIndicator(status, icon_name=icon_name)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels.pack_start(_label(title, "ds-card-title"), False, False, 0)
        if detail:
            labels.pack_start(_label(detail, "ds-secondary-text"), False, False, 0)
        self.pack_start(indicator, False, False, 0)
        self.pack_start(labels, True, True, 0)


class StatusIndicator(Gtk.Box):
    """Shared icon + semantic status label used by lists and metric summaries."""

    def __init__(self, status: str, text: str = "", icon_name: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        normalized = status if status in {"success", "warning", "danger", "info", "muted"} else "muted"
        icon_name = icon_name or {
            "success": "emblem-ok-symbolic",
            "warning": "dialog-warning-symbolic",
            "danger": "dialog-error-symbolic",
            "info": "dialog-information-symbolic",
            "muted": "dialog-information-symbolic",
        }[normalized]
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.MENU)
        _class(icon, "ds-status-icon", f"ds-status-{normalized}")
        self.pack_start(icon, False, False, 0)
        self.label = _label(text, f"ds-status-{normalized}")
        self.label.set_no_show_all(True)
        self.label.set_visible(bool(text))
        self.pack_start(self.label, False, False, 0)
        self.get_accessible().set_name(text or normalized)

    def set_text(self, text: str) -> None:
        self.label.set_text(text)
        self.label.set_visible(bool(text))


class SelectableDriveCard(Gtk.Button):
    def __init__(self, model: str, detail: str, status: str, selected: bool = False,
                 on_select: Callable[[], None] | None = None, icon_name: str = "drive-harddisk-symbolic"):
        super().__init__(relief=Gtk.ReliefStyle.NONE)
        _class(self, *(('ds-selectable-card', 'selected') if selected else ('ds-selectable-card',)))
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(24)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        labels.pack_start(_label(model, "ds-card-title"), False, False, 0)
        labels.pack_start(_label(detail, "ds-secondary-text"), False, False, 0)
        labels.pack_start(_label(status, "ds-secondary-text"), False, False, 0)
        content.pack_start(icon, False, False, 0)
        content.pack_start(labels, True, True, 0)
        check = Gtk.Image.new_from_icon_name("emblem-ok-symbolic", Gtk.IconSize.BUTTON)
        check.set_pixel_size(18)
        check.get_style_context().add_class("ds-icon")
        check.set_visible(selected)
        check.set_no_show_all(not selected)
        content.pack_end(check, False, False, 0)
        self.add(content)
        self.get_accessible().set_name(f"{model}, {detail}, {status}")
        if on_select:
            self.connect("clicked", lambda _button: on_select())


class SelectableProfileCard(Gtk.RadioButton):
    def __init__(
        self,
        group: Gtk.RadioButton | None,
        title: str,
        detail: str,
        icon_name: str,
        active_label: str = "✓",
    ):
        super().__init__(group=group)
        self.set_mode(False)
        _class(self, "ds-selectable-card")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        content.set_halign(Gtk.Align.CENTER)
        content.set_valign(Gtk.Align.CENTER)
        content.set_margin_top(6)
        content.set_margin_bottom(6)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(26)
        icon.set_halign(Gtk.Align.CENTER)
        _class(icon, "ds-icon")
        title_label = Gtk.Label(label=title, xalign=0.5)
        title_label.set_halign(Gtk.Align.CENTER)
        _class(title_label, "ds-card-title")
        detail_label = Gtk.Label(label=detail, xalign=0.5, wrap=True)
        detail_label.set_halign(Gtk.Align.CENTER)
        _class(detail_label, "ds-secondary-text")
        self._active_label_text = active_label
        self._active_badge = Gtk.Label(label=active_label, xalign=0.5)
        self._active_badge.set_halign(Gtk.Align.CENTER)
        self._active_badge.set_size_request(-1, 18)
        _class(self._active_badge, "ds-status-success")
        # Keep a reserved status slot so active and inactive cards share the
        # same icon/title/description baseline and never jump vertically.
        self._active_badge.set_no_show_all(False)
        content.pack_start(icon, False, False, 0)
        content.pack_start(title_label, False, False, 0)
        content.pack_start(detail_label, False, False, 0)
        content.pack_start(self._active_badge, False, False, 0)
        self.add(content)
        self.get_accessible().set_name(f"{title}. {detail}")
        self.connect("toggled", self._sync_selected_class)
        self._sync_selected_class()

    def _sync_selected_class(self, *_args) -> None:
        ctx = self.get_style_context()
        active = self.get_active()
        if active:
            ctx.add_class("selected")
        else:
            ctx.remove_class("selected")
        if hasattr(self, "_active_badge"):
            self._active_badge.set_text(self._active_label_text if active else "")
            self._active_badge.set_visible(True)


class SectionGroup(Gtk.Box):
    def __init__(self, title: str = "", spacing: int = 10):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        if title:
            self.title_label = _label(title, "ds-section-title")
            self.pack_start(self.title_label, False, False, 0)
        else:
            self.title_label = None


class SettingsGroup(Gtk.Box):
    """Shared settings surface used by management and preference pages."""

    def __init__(self, title: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        _class(self, "ds-settings-group")
        self.title_label = _label(title, "ds-section-title") if title else None
        if self.title_label is not None:
            self.title_label.set_margin_bottom(6)
            self.pack_start(self.title_label, False, False, 0)


class SettingsRow(Gtk.Box):
    """Consistent label/control row without introducing a card per setting."""

    def __init__(self, title: str, control: Gtk.Widget, description: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        _class(self, "ds-settings-row")
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels.set_valign(Gtk.Align.CENTER)
        primary = _label(title, "ds-card-title")
        labels.pack_start(primary, False, False, 0)
        if description:
            labels.pack_start(_label(description, "ds-secondary-text"), False, False, 0)
        control.set_valign(Gtk.Align.CENTER)
        control.get_accessible().set_name(title)
        self.pack_start(labels, True, True, 0)
        self.pack_end(control, False, False, 0)


class ManagementRow(Gtk.ListBoxRow):
    def __init__(self, title: str, detail: str = "", icon_name: str = "application-x-addon-symbolic"):
        super().__init__()
        _class(self, "ds-management-row")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(30)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.title_label = _label(title, "ds-card-title")
        self.detail_label = _label(detail, "ds-secondary-text")
        self.detail_label.set_ellipsize(Pango.EllipsizeMode.END)
        labels.pack_start(self.title_label, False, False, 0)
        labels.pack_start(self.detail_label, False, False, 0)
        row.pack_start(icon, False, False, 0)
        row.pack_start(labels, True, True, 0)
        self.add(row)


class MasterDetailLayout(Gtk.Box):
    """Two independently scrollable panes; callers own row/detail behavior."""
    def __init__(self, list_widget: Gtk.Widget, detail_widget: Gtk.Widget, list_width: int = 330):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.list_scroll = Gtk.ScrolledWindow()
        self.list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.list_scroll.set_size_request(list_width, -1)
        self.list_scroll.add(list_widget)
        self.detail_scroll = Gtk.ScrolledWindow()
        self.detail_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.detail_scroll.add(detail_widget)
        self.pack_start(self.list_scroll, False, True, 0)
        self.pack_start(self.detail_scroll, True, True, 0)
        self.connect("size-allocate", self._resize)

    def _resize(self, _widget, allocation) -> None:
        # Panes retain usable widths while fitting the actual available content.
        self.list_scroll.set_size_request(min(360, max(240, int(allocation.width * .34))), -1)


class EmptyState(Gtk.Box):
    def __init__(self, title: str, detail: str = "", icon_name: str = "dialog-information-symbolic"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_margin_top(24)
        icon = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(38)
        _class(icon, "ds-icon")
        self.pack_start(icon, False, False, 0)
        self.pack_start(_label(title, "ds-card-title"), False, False, 0)
        if detail:
            self.pack_start(_label(detail, "ds-secondary-text"), False, False, 0)


class UsageRing(Gtk.DrawingArea):
    """Accessible Cairo ring for estimated remaining device endurance."""
    def __init__(self, value: float | None, text: str, size: int = 150):
        super().__init__(width_request=size, height_request=size)
        self.value = value
        self.text = text
        self.get_accessible().set_name(f"Estimated remaining endurance: {text}")
        self.set_tooltip_text(f"Estimated remaining endurance: {text}")
        self.connect("draw", self._draw)

    def _draw(self, widget, cr):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        radius = max(18, min(width, height) * .36)
        cx, cy = width / 2, height / 2
        color = widget.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_line_width(max(7, radius * .16))
        cr.set_source_rgba(color.red, color.green, color.blue, .18)
        cr.arc(cx, cy, radius, -1.5708, 4.7124)
        cr.stroke()
        if self.value is not None:
            style = widget.get_style_context()
            accent = style.get_color(Gtk.StateFlags.LINK)
            cr.set_source_rgba(accent.red, accent.green, accent.blue, 1)
            cr.arc(cx, cy, radius, -1.5708, -1.5708 + 6.2832 * max(0, min(100, self.value)) / 100)
            cr.stroke()
        cr.set_source_rgba(color.red, color.green, color.blue, 1)
        cr.select_font_face("Sans", 0, 1)
        cr.set_font_size(25)
        ext = cr.text_extents(self.text)
        cr.move_to(cx - ext.width / 2, cy + ext.height / 2)
        cr.show_text(self.text)
        return False


class HistoryChart(Gtk.DrawingArea):
    """Time-domain chart with readable ticks and explicit missing-data gaps."""
    def __init__(self, points: list[tuple[float, float]], formatter: Callable[[float], str], accessible_name: str = "History chart",
                 date_formatter: Callable[[float], str] | None = None,
                 domain: tuple[float, float] | None = None,
                 axis_formatter: Callable[[float, float], str] | None = None):
        super().__init__(height_request=210)
        self.points = sorted(points)
        self.formatter = formatter
        self.date_formatter = date_formatter or (lambda value: datetime.fromtimestamp(value).astimezone().strftime("%x %H:%M"))
        self.axis_formatter = axis_formatter or (lambda value, _step: formatter(value))
        self.domain = domain or ((self.points[0][0], self.points[-1][0]) if self.points else (0.0, 1.0))
        self.get_accessible().set_name(accessible_name)
        self.set_has_tooltip(True)
        self.connect("draw", self._draw)
        self.connect("query-tooltip", self._tooltip)

    def _geometry(self, width, height):
        values = [value for _, value in self.points]
        minimum, maximum = min(values), max(values)
        if minimum == maximum:
            pad = max(abs(minimum) * .05, 1)
            minimum -= pad
            maximum += pad
        desired_step = (maximum - minimum) / 4
        power = 10 ** math.floor(math.log10(desired_step))
        step = next((factor * power for factor in (1, 2, 2.5, 5, 10) if factor * power >= desired_step), 10 * power)
        low = math.floor(minimum / step) * step
        high = math.ceil(maximum / step) * step
        if high == low:
            high += step
        return 64, width - 14, 14, height - 42, low, high, step

    @staticmethod
    def _color(style: Gtk.StyleContext, name: str, fallback: Gdk.RGBA) -> Gdk.RGBA:
        found, color = style.lookup_color(name)
        return color if found else fallback

    def _draw(self, widget, cr):
        width, height = widget.get_allocated_width(), widget.get_allocated_height()
        style = widget.get_style_context()
        color = style.get_color(Gtk.StateFlags.NORMAL)
        if not self.points:
            return False
        left, right, top, bottom, low, high, step = self._geometry(width, height)
        grid = self._color(style, "ds_chart_grid", color)
        axis = self._color(style, "ds_chart_axis", color)
        accent = self._color(style, "ds_accent", color)
        cr.set_font_size(12)
        tick_count = int(round((high - low) / step))
        for index in range(tick_count + 1):
            value = low + index * step
            y = bottom - (value - low) / (high - low) * (bottom - top)
            cr.set_source_rgba(grid.red, grid.green, grid.blue, .58)
            cr.move_to(left, y); cr.line_to(right, y); cr.stroke()
            cr.set_source_rgba(axis.red, axis.green, axis.blue, .94)
            cr.move_to(2, y + 4); cr.show_text(self.axis_formatter(value, step))
        start, end = self.domain
        span = max(1e-6, end - start)
        x_ticks = 6 if width >= 900 else 4 if width >= 600 else 2
        cr.set_source_rgba(axis.red, axis.green, axis.blue, .94)
        for index in range(x_ticks):
            timestamp = start + span * index / (x_ticks - 1)
            label = self.date_formatter(timestamp)
            ext = cr.text_extents(label)
            x = left + (right - left) * index / (x_ticks - 1)
            cr.move_to(max(left, min(right - ext.width, x - ext.width / 2)), height - 8)
            cr.show_text(label)
        intervals = [self.points[i][0] - self.points[i-1][0] for i in range(1, len(self.points))]
        cadence = median(intervals) if len(intervals) >= 2 else span * .1
        max_gap = min(span * .25, max(span * .06, cadence * 3))
        segments = []
        segment = []
        previous = None
        for timestamp, value in self.points:
            x = left + (right-left) * (timestamp-start)/span
            y = bottom - (bottom-top) * (value-low)/(high-low)
            if previous is None or timestamp - previous[0] > max_gap:
                if segment:
                    segments.append(segment)
                segment = []
            segment.append((x, y))
            previous = (timestamp, value)
        if segment:
            segments.append(segment)
        cr.set_source_rgba(accent.red, accent.green, accent.blue, 1)
        cr.set_line_width(2.5)
        for points in segments:
            if len(points) < 2:
                continue
            cr.move_to(*points[0])
            for point in points[1:]:
                cr.line_to(*point)
            cr.stroke()
        for points in segments:
            for x, y in points:
                cr.arc(x, y, 3.5, 0, 6.2832)
                cr.fill()
        return False

    def _tooltip(self, _widget, x, y, _keyboard, tooltip):
        if len(self.points) < 1:
            return False
        width = self.get_allocated_width()
        left, right, top, bottom, low, high, _step = self._geometry(width, self.get_allocated_height())
        start, end = self.domain
        nearest = min(self.points, key=lambda p: abs((left+(right-left)*(p[0]-start)/max(1e-6, end-start))-x))
        tooltip.set_text(f"{datetime.fromtimestamp(nearest[0]).strftime('%Y-%m-%d %H:%M')} · {self.formatter(nearest[1])}")
        return True


CONTENT_WIDE_PX = 1000
CONTENT_MEDIUM_PX = 700


def content_width_tier(width: int) -> str:
    """Return adaptive layout tier ('wide', 'medium', 'narrow') for usable content width."""
    if width >= CONTENT_WIDE_PX:
        return "wide"
    if width >= CONTENT_MEDIUM_PX:
        return "medium"
    return "narrow"


def format_decimal(value: float, decimals: int = 2, language: str = "en") -> str:
    """Format a floating-point metric with locale-appropriate decimal separator."""
    formatted = f"{value:,.{decimals}f}"
    if language == "tr":
        return formatted.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return formatted


def format_integer(value: int, language: str = "en") -> str:
    """Format an integer with locale-appropriate thousands separator (1.142 in tr, 1,142 in en)."""
    formatted = f"{int(value):,}"
    return formatted.replace(",", ".") if language == "tr" else formatted


def _populate_menu_box(
    menu_box: Gtk.Box,
    items: Iterable[tuple],
    on_trigger: Callable[[Callable[[], None]], None],
) -> list[tuple[str, Callable[[], None], bool, bool]]:
    for child in list(menu_box.get_children()):
        menu_box.remove(child)
    parsed: list[tuple[str, Callable[[], None], bool, bool]] = []
    for raw in items:
        if raw is None or (isinstance(raw, str) and raw == "---") or (isinstance(raw, tuple) and raw[0] == "---"):
            sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            menu_box.pack_start(sep, False, False, 2)
            continue
        icon_name = ""
        if len(raw) == 5:
            label, callback, sensitive, destructive, icon_name = raw
        elif len(raw) == 4:
            label, callback, sensitive, destructive = raw
        else:
            label, callback, sensitive = raw
            destructive = False
        parsed.append((label, callback, bool(sensitive), bool(destructive)))
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        _class(btn, "ds-menu-item")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if icon_name:
            img = Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.MENU)
            img.set_pixel_size(15)
            row.pack_start(img, False, False, 0)
        lbl = Gtk.Label(label=label, xalign=0)
        row.pack_start(lbl, True, True, 0)
        btn.add(row)
        btn.set_sensitive(bool(sensitive))
        if destructive:
            _class(btn, "ds-status-danger")
        btn.connect("clicked", lambda _b, cb=callback: on_trigger(cb))
        menu_box.pack_start(btn, False, False, 0)
    menu_box.show_all()
    return parsed


class ContextActionMenu:
    """Shared right-click / keyboard contextual popover menu for management rows."""

    def __init__(self, relative_to: Gtk.Widget | None = None) -> None:
        self.popover = Gtk.Popover()
        if relative_to is not None:
            self.popover.set_relative_to(relative_to)
        self.popover.set_modal(True)
        self.popover.set_constrain_to(Gtk.PopoverConstraint.WINDOW)
        _class(self.popover, "ds-popover")
        _class(self.popover, "ds-overflow-popover")
        self._menu_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=4)
        self.popover.add(self._menu_box)
        self._items_data: list[tuple[str, Callable[[], None], bool, bool]] = []

    def popup_for_widget(
        self,
        widget: Gtk.Widget,
        items: Iterable[tuple],
        *,
        x: float | None = None,
        y: float | None = None,
    ) -> None:
        self._items_data = _populate_menu_box(self._menu_box, items, self._on_item_clicked)
        if not self._items_data:
            return
        self.popover.set_relative_to(widget)
        if x is not None and y is not None:
            rect = Gdk.Rectangle()
            rect.x = int(x)
            rect.y = int(y)
            rect.width = 1
            rect.height = 1
            self.popover.set_pointing_to(rect)
            self.popover.set_position(Gtk.PositionType.BOTTOM)
        else:
            self.popover.set_pointing_to(None)
            self.popover.set_position(Gtk.PositionType.BOTTOM)
        self.popover.popup()

    def popdown(self) -> None:
        self.popover.popdown()
        self.popover.hide()

    def _on_item_clicked(self, callback: Callable[[], None]) -> None:
        self.popdown()
        callback()


class OverflowMenuButton(Gtk.MenuButton):
    """Reliable GTK3 overflow menu button backed by a shown Gtk.Popover."""

    def __init__(
        self,
        items: Iterable[tuple] = (),
        *,
        tooltip: str = "",
        accessible_name: str = "",
        icon_name: str = "view-more-symbolic",
    ) -> None:
        super().__init__()
        _class(self, "ds-overflow-btn")
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_valign(Gtk.Align.CENTER)
        self.set_image(Gtk.Image.new_from_icon_name(resolve_symbolic_icon(icon_name), Gtk.IconSize.BUTTON))
        if tooltip:
            self.set_tooltip_text(tooltip)
        if accessible_name or tooltip:
            self.get_accessible().set_name(accessible_name or tooltip)
        self._menu_popover = Gtk.Popover.new(self)
        self._menu_popover.set_modal(True)
        self._menu_popover.set_constrain_to(Gtk.PopoverConstraint.WINDOW)
        self._menu_popover.set_position(Gtk.PositionType.BOTTOM)
        _class(self._menu_popover, "ds-popover")
        _class(self._menu_popover, "ds-overflow-popover")
        self._menu_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=4)
        self._menu_popover.add(self._menu_box)
        self.set_popover(self._menu_popover)
        self._items_data: list[tuple[str, Callable[[], None], bool, bool]] = []
        self.set_items(items)

    def set_items(self, items: Iterable[tuple]) -> None:
        self._items_data = _populate_menu_box(self._menu_box, items, self._on_item_clicked)
        self.set_sensitive(any(sens for _l, _cb, sens, _d in self._items_data))

    def _on_item_clicked(self, callback: Callable[[], None]) -> None:
        self.popdown()
        callback()

    def popup(self) -> None:
        self._menu_box.show_all()
        self._menu_popover.popup()

    def popdown(self) -> None:
        self._menu_popover.popdown()
        self._menu_popover.hide()
