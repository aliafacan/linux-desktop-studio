from __future__ import annotations

import sys
import main
from preferences import AppPreferences


def test_main_restore_startup_layout_cli(monkeypatch):
    called = []
    monkeypatch.setattr(sys, "argv", ["main.py", "--restore-startup-layout"])
    monkeypatch.setattr(main.PreferencesStore, "load", lambda self: AppPreferences(language="tr", theme="dark"))
    monkeypatch.setattr(main, "restore_startup_layout", lambda store: called.append(True) or 0)
    assert main.main() == 0
    assert called == [True]


def test_main_watch_desktop_cli(monkeypatch):
    called = []
    monkeypatch.setattr(sys, "argv", ["main.py", "--watch-desktop"])
    monkeypatch.setattr(main.PreferencesStore, "load", lambda self: AppPreferences(language="tr", theme="dark"))
    monkeypatch.setattr(main, "watch_desktop", lambda store: called.append(True) or 0)
    assert main.main() == 0
    assert called == [True]
