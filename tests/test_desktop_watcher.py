from __future__ import annotations

from types import SimpleNamespace

from desktop_watcher import DesktopWatcher
from layout_store import LayoutRecord
from preferences import AppPreferences


class _FakePrefsStore:
    def __init__(self, key: str | None):
        self.key = key

    def load(self) -> AppPreferences:
        return AppPreferences(language="tr", theme="dark", startup_layout_key=self.key)


def test_desktop_watcher_apply_layout_invokes_restore(monkeypatch):
    applied = []
    watcher = DesktopWatcher(_FakePrefsStore("work"))
    watcher._GLib = SimpleNamespace(SOURCE_REMOVE=False)
    monkeypatch.setattr(
        watcher._layout_store,
        "get_layout",
        lambda key: LayoutRecord(key=key, name="Work", saved_at="2026-01-01", item_count=1, layout={"a": "1,2"}),
    )
    monkeypatch.setattr(watcher._layout_service, "restore_layout", lambda layout: applied.append(layout) or 1)

    res = watcher._apply_layout("work")
    assert res is False
    assert applied == [{"a": "1,2"}]


def test_desktop_watcher_skips_when_startup_key_changed(monkeypatch):
    applied = []
    watcher = DesktopWatcher(_FakePrefsStore("other"))
    watcher._GLib = SimpleNamespace(SOURCE_REMOVE=False)
    monkeypatch.setattr(watcher._layout_service, "restore_layout", lambda layout: applied.append(layout) or 1)

    res = watcher._apply_layout("work")
    assert res is False
    assert applied == []
