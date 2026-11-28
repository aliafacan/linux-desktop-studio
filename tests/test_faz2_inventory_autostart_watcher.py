from __future__ import annotations

import json
import os
from pathlib import Path
import time
import pytest

from applications import UnifiedApplication
from studio.core.app_inventory import (
    detect_broken_desktop_entries,
    export_inventory_json,
    find_sourcedock_binary,
    install_scope,
)
from studio.core.atomic_io import UnsafePathError, atomic_write_json, atomic_write_text, safe_resolve_under
from studio.core.history import ActionHistoryStore
from studio.core.redaction import redact_sensitive_text
from studio.desktop.watcher_lock import WatcherInstanceLock, WatcherPauseController
from studio.startup import xdg_autostart
from studio.startup.xdg_autostart import (
    create_xdg_autostart_entry,
    detect_duplicate_autostart_entries,
    list_xdg_autostart_entries,
    remove_user_xdg_autostart_entry,
    set_xdg_autostart_enabled,
    strip_exec_field_codes,
    update_xdg_autostart_entry,
)


def test_atomic_io_and_symlink_protection(tmp_path):
    target = tmp_path / "data.json"
    atomic_write_json(target, {"ok": True})
    assert json.loads(target.read_text(encoding="utf-8")) == {"ok": True}

    link = tmp_path / "link.txt"
    link.symlink_to(target)
    with pytest.raises(UnsafePathError):
        atomic_write_text(link, "bad")

    with pytest.raises(UnsafePathError):
        safe_resolve_under(tmp_path, tmp_path / ".." / "outside")


def test_watcher_instance_lock_and_pause_contract(tmp_path):
    lock_file = tmp_path / "watcher.lock"
    lock1 = WatcherInstanceLock(lock_file)
    lock2 = WatcherInstanceLock(lock_file)
    assert lock1.acquire() is True
    assert lock2.acquire() is False
    lock1.release()
    assert lock2.acquire() is True
    lock2.release()

    pause_file = tmp_path / "watcher.pause"
    pc = WatcherPauseController(pause_file)
    assert pc.is_paused() is False
    pc.pause(ttl_seconds=10.0)
    assert pc.is_paused() is True
    pc.resume()
    assert pc.is_paused() is False

    # Dead PID pause file auto-clears
    atomic_write_json(pause_file, {"pid": 99999999, "expires_at": time.time() + 60.0})
    assert pc.is_paused() is False


def test_xdg_autostart_priority_override_conditions_and_duplicates(tmp_path, monkeypatch):
    cfg_home = tmp_path / "cfg_home"
    sys_cfg = tmp_path / "etc_xdg"
    usr_auto = cfg_home / "autostart"
    sys_auto = sys_cfg / "autostart"
    usr_auto.mkdir(parents=True)
    sys_auto.mkdir(parents=True)

    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg_home))
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(sys_cfg))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Zorin:GNOME")

    # System entry
    (sys_auto / "sysapp.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=SysApp\nExec=/bin/true\n",
        encoding="utf-8",
    )
    # Incompatible OnlyShowIn entry
    (usr_auto / "kdeonly.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=KDEOnly\nExec=/bin/true\nOnlyShowIn=KDE;\n",
        encoding="utf-8",
    )
    # Broken symlink
    (usr_auto / "broken.desktop").symlink_to(tmp_path / "nonexistent.desktop")

    entries = list_xdg_autostart_entries()
    by_name = {e.filename: e for e in entries}
    assert by_name["sysapp.desktop"].is_system is True
    assert by_name["sysapp.desktop"].enabled is True
    assert by_name["kdeonly.desktop"].desktop_compatible is False
    assert by_name["broken.desktop"].broken_symlink is True

    # User override disables sysapp without touching /etc/xdg
    set_xdg_autostart_enabled(by_name["sysapp.desktop"], False)
    assert "Hidden=true" not in (sys_auto / "sysapp.desktop").read_text(encoding="utf-8")
    assert "Hidden=true" in (usr_auto / "sysapp.desktop").read_text(encoding="utf-8")

    # Create, update, duplicate detection, and remove
    p1 = create_xdg_autostart_entry("Demo Tool", "/bin/true %u", working_dir=str(tmp_path))
    p2 = create_xdg_autostart_entry("Demo Tool 2", "/bin/true", working_dir=str(tmp_path))
    entries2 = list_xdg_autostart_entries()
    dups = detect_duplicate_autostart_entries(entries2)
    assert any(d.reason == "identical_exec" and d.confidence == "high" for d in dups)

    demo_entry = next(e for e in entries2 if e.path == p1)
    update_xdg_autostart_entry(demo_entry, name="Demo Renamed", exec_cmd="/bin/echo ok")
    assert "Name=Demo Renamed" in p1.read_text(encoding="utf-8")

    remove_user_xdg_autostart_entry(demo_entry)
    assert not p1.exists()
    p2.unlink(missing_ok=True)
    assert strip_exec_field_codes("/usr/bin/app %U --flag") == "/usr/bin/app --flag"


def test_app_inventory_schema1_export_and_broken_desktop(tmp_path, monkeypatch):
    app = UnifiedApplication(
        id="org.example.App",
        name="Example App",
        source="flatpak",
        version="1.2.3",
        package_name="org.example.App",
        desktop_file=str(Path.home() / ".local/share/applications/org.example.App.desktop"),
    )
    assert install_scope(app) == "user"
    exported = json.loads(export_inventory_json([app], autostart_desktop_names={"org.example.App.desktop"}))
    assert exported["schema"] == 1
    assert exported["applications"][0]["package"] == "org.example.App"
    assert exported["applications"][0]["scope"] == "user"
    assert exported["applications"][0]["autostart"] is True

    # Sourcedock absent vs present
    monkeypatch.setattr("shutil.which", lambda cmd: None)
    monkeypatch.setattr(Path, "is_file", lambda self: False)
    assert find_sourcedock_binary() is None

    broken_dir = tmp_path / "apps"
    broken_dir.mkdir()
    (broken_dir / "bad.desktop").write_text(
        "[Desktop Entry]\nName=Bad\nExec=/nonexistent/bin/xyz123\n",
        encoding="utf-8",
    )
    # Restore Path.is_file for detect_broken_desktop_entries
    monkeypatch.undo()
    issues = detect_broken_desktop_entries([str(broken_dir)])
    assert any(i.kind == "missing_executable" for i in issues)


def test_history_redaction(tmp_path):
    hist = ActionHistoryStore(tmp_path / "history.json")
    entry = hist.record(
        category="autostart",
        action="test",
        target="demo",
        status="success",
        detail="Authorization: Bearer secret123 password=mysecret",
    )
    assert "secret123" not in entry.detail
    assert "mysecret" not in entry.detail
    assert redact_sensitive_text("token=abc") == "token=[REDACTED]"
