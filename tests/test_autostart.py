from __future__ import annotations

import autostart
from autostart import AutostartManager, WatcherAutostartManager


def test_autostart_manager_enable_disable(tmp_path, monkeypatch):
    auto_dir = tmp_path / "autostart"
    autoload_file = auto_dir / "zorin-desktop-studio-autoload.desktop"
    monkeypatch.setattr(autostart, "AUTOSTART_DIR", auto_dir)
    monkeypatch.setattr(autostart, "AUTOSTART_FILE", autoload_file)

    mgr = AutostartManager(script_path=str(tmp_path / "main.py"))
    assert mgr.file_path == autoload_file
    assert mgr.is_enabled() is False

    mgr.enable()
    assert mgr.is_enabled() is True
    content = autoload_file.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "--restore-startup-layout" in content
    assert "X-GNOME-Autostart-enabled=true" in content

    mgr.disable()
    assert mgr.is_enabled() is False


def test_watcher_autostart_manager_enable_disable(tmp_path, monkeypatch):
    auto_dir = tmp_path / "autostart"
    watcher_file = auto_dir / "zorin-desktop-studio-watcher.desktop"
    monkeypatch.setattr(autostart, "AUTOSTART_DIR", auto_dir)
    monkeypatch.setattr(autostart, "WATCHER_AUTOSTART_FILE", watcher_file)

    mgr = WatcherAutostartManager(script_path=str(tmp_path / "main.py"))
    assert mgr.file_path == watcher_file
    assert mgr.is_enabled() is False

    mgr.enable()
    assert mgr.is_enabled() is True
    content = watcher_file.read_text(encoding="utf-8")
    assert "--watch-desktop" in content
    assert "X-GNOME-Autostart-enabled=true" in content

    mgr.disable()
    assert mgr.is_enabled() is False
