"""Centralized, non-blocking toast notification manager for Desktop Studio."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango


DEFAULT_TIMEOUTS_MS: dict[str, int | None] = {
    "info": 4000,
    "success": 3000,
    "warning": 7000,
    "error": 7000,
    "critical": None,
}

_SEVERITY_ICONS: dict[str, str] = {
    "info": "dialog-information-symbolic",
    "success": "emblem-ok-symbolic",
    "warning": "dialog-warning-symbolic",
    "error": "dialog-error-symbolic",
    "critical": "dialog-error-symbolic",
}


@dataclass
class _ToastEntry:
    toast_id: int
    dedupe_key: str | None
    severity: str
    widget: Gtk.Box
    label: Gtk.Label
    timer_id: int | None = None


class ToastManager:
    """Manages a bounded stack of compact, theme-aware toast notifications."""

    def __init__(self, *, max_visible: int = 3, language: str = "tr") -> None:
        self.max_visible = max_visible
        self.language = language
        self.container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.container.set_halign(Gtk.Align.END)
        self.container.set_valign(Gtk.Align.END)
        self.container.set_margin_end(16)
        self.container.set_margin_bottom(16)
        self.container.set_no_show_all(True)
        self.container.hide()

        self._entries: list[_ToastEntry] = []
        self._next_id = 1
        self._destroyed = False
        self._prefs_provider: Callable[[], object] | None = None
        self.container.connect("destroy", self._on_destroy)

    def bind_preferences(self, provider: Callable[[], object]) -> None:
        self._prefs_provider = provider

    def set_language(self, language: str) -> None:
        self.language = language

    def _tr(self, tr_text: str, en_text: str) -> str:
        return tr_text if self.language == "tr" else en_text

    def _should_suppress(self, severity: str, persistent: bool) -> bool:
        if persistent or severity in {"error", "critical"}:
            return False
        if self._prefs_provider is None:
            return False
        prefs = self._prefs_provider()
        if severity == "success" and not getattr(prefs, "notify_success", True):
            return True
        if severity == "info" and not getattr(prefs, "notify_info", True):
            return True
        return False

    def _resolved_timeout(self, severity: str, timeout_ms: int | None, persistent: bool) -> int | None:
        if persistent or severity == "critical":
            return None
        if timeout_ms is not None:
            return max(1000, int(timeout_ms))
        if self._prefs_provider is not None and severity in {"info", "success"}:
            sec = getattr(self._prefs_provider(), "notify_timeout_sec", 0)
            if isinstance(sec, int) and sec > 0:
                return sec * 1000
        return DEFAULT_TIMEOUTS_MS.get(severity, 4000)

    def notify(
        self,
        message: str,
        *,
        severity: str = "info",
        timeout_ms: int | None = None,
        action: tuple[str, Callable[[], None]] | None = None,
        dedupe_key: str | None = None,
        persistent: bool = False,
    ) -> int | None:
        if self._destroyed or not message:
            return None
        if self._should_suppress(severity, persistent):
            return None

        # Deduplicate when enabled or explicit dedupe_key matches
        dedupe_enabled = True
        if self._prefs_provider is not None:
            dedupe_enabled = getattr(self._prefs_provider(), "notify_dedupe", True)
        if dedupe_key and dedupe_enabled:
            existing = next((e for e in self._entries if e.dedupe_key == dedupe_key), None)
            if existing is not None:
                self._cancel_timer(existing)
                self._remove_entry(existing)

        toast_id = self._next_id
        self._next_id += 1

        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ctx = card.get_style_context()
        ctx.add_class("ds-toast")
        ctx.add_class(f"ds-toast-{severity}")
        card.set_size_request(280, -1)

        icon = Gtk.Image.new_from_icon_name(
            _SEVERITY_ICONS.get(severity, "dialog-information-symbolic"),
            Gtk.IconSize.MENU,
        )
        icon.set_pixel_size(16)
        icon.set_valign(Gtk.Align.CENTER)
        card.pack_start(icon, False, False, 0)

        label = Gtk.Label(label=message, xalign=0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_max_width_chars(44)
        label.get_style_context().add_class("ds-toast-text")
        card.pack_start(label, True, True, 0)

        if action is not None:
            act_label, act_cb = action
            act_btn = Gtk.Button(label=act_label)
            act_btn.get_style_context().add_class("ds-toast-action")
            act_btn.set_valign(Gtk.Align.CENTER)
            act_btn.connect("clicked", lambda _b, tid=toast_id, cb=act_cb: (self.dismiss(tid), cb()))
            card.pack_start(act_btn, False, False, 0)

        close_btn = Gtk.Button()
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.get_style_context().add_class("ds-toast-close")
        close_btn.set_image(Gtk.Image.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU))
        close_btn.set_tooltip_text(self._tr("Kapat", "Dismiss"))
        close_btn.get_accessible().set_name(self._tr("Bildirimi kapat", "Dismiss notification"))
        close_btn.set_valign(Gtk.Align.CENTER)
        close_btn.connect("clicked", lambda _b, tid=toast_id: self.dismiss(tid))
        card.pack_end(close_btn, False, False, 0)

        entry = _ToastEntry(toast_id=toast_id, dedupe_key=dedupe_key, severity=severity, widget=card, label=label)
        self._entries.append(entry)
        self.container.pack_end(card, False, False, 0)
        card.show_all()
        self.container.show()

        # Bound queue size (evict oldest non-critical toast first)
        while len(self._entries) > self.max_visible:
            evict = next((e for e in self._entries if e.severity != "critical"), self._entries[0])
            self._cancel_timer(evict)
            self._remove_entry(evict)

        resolved_ms = self._resolved_timeout(severity, timeout_ms, persistent)
        if resolved_ms is not None:
            entry.timer_id = GLib.timeout_add(resolved_ms, self._on_timeout, toast_id)
        return toast_id

    def dismiss(self, toast_id: int) -> bool:
        entry = next((e for e in self._entries if e.toast_id == toast_id), None)
        if entry is None:
            return False
        self._cancel_timer(entry)
        self._remove_entry(entry)
        return True

    def dismiss_by_key(self, dedupe_key: str) -> None:
        for entry in [e for e in self._entries if e.dedupe_key == dedupe_key]:
            self._cancel_timer(entry)
            self._remove_entry(entry)

    def clear_non_critical(self) -> None:
        for entry in [e for e in self._entries if e.severity != "critical"]:
            self._cancel_timer(entry)
            self._remove_entry(entry)

    def cleanup(self) -> None:
        self._destroyed = True
        for entry in list(self._entries):
            self._cancel_timer(entry)
            self._remove_entry(entry)

    def active_count(self) -> int:
        return len(self._entries)

    def _on_timeout(self, toast_id: int) -> bool:
        entry = next((e for e in self._entries if e.toast_id == toast_id), None)
        if entry is not None:
            entry.timer_id = None
            self._remove_entry(entry)
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _cancel_timer(entry: _ToastEntry) -> None:
        if entry.timer_id is not None:
            GLib.source_remove(entry.timer_id)
            entry.timer_id = None

    def _remove_entry(self, entry: _ToastEntry) -> None:
        if entry in self._entries:
            self._entries.remove(entry)
        if entry.widget.get_parent() is self.container:
            self.container.remove(entry.widget)
        if not self._entries:
            self.container.hide()

    def _on_destroy(self, _widget: Gtk.Widget) -> None:
        self.cleanup()
