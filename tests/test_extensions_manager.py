"""Unit tests for general GNOME Shell extensions manager."""

from __future__ import annotations

import json
from pathlib import Path

from studio.extensions.manager import (
    detect_extension_conflicts,
    list_installed_extensions,
    uninstall_user_extension,
)
from studio.extensions.models import ExtensionInfo


def test_list_installed_extensions_scans_user_and_system_and_checks_compat(tmp_path: Path, monkeypatch) -> None:
    user_dir = tmp_path / "user"
    sys_dir = tmp_path / "system"

    ext1 = user_dir / "ext1@example.com"
    ext1.mkdir(parents=True)
    (ext1 / "metadata.json").write_text(
        json.dumps(
            {
                "uuid": "ext1@example.com",
                "name": "Ext One",
                "description": "User extension",
                "version": 12,
                "shell-version": ["43", "44"],
            }
        ),
        encoding="utf-8",
    )
    (ext1 / "prefs.js").write_text("// prefs", encoding="utf-8")

    ext2 = sys_dir / "sys@example.com"
    ext2.mkdir(parents=True)
    (ext2 / "metadata.json").write_text(
        json.dumps(
            {
                "uuid": "sys@example.com",
                "name": "Sys Ext",
                "shell-version": ["40"],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr("studio.extensions.manager._read_enabled_uuids_via_cli", lambda: {"ext1@example.com"})
    items = list_installed_extensions(shell_version="43.9", user_dir=user_dir, system_dirs=(sys_dir,))

    by_uuid = {item.uuid: item for item in items}
    assert by_uuid["ext1@example.com"].enabled is True
    assert by_uuid["ext1@example.com"].scope == "user"
    assert by_uuid["ext1@example.com"].has_prefs is True
    assert by_uuid["ext1@example.com"].compatible is True

    assert by_uuid["sys@example.com"].enabled is False
    assert by_uuid["sys@example.com"].scope == "system"
    assert by_uuid["sys@example.com"].compatible is False
    assert by_uuid["sys@example.com"].state == "OUT_OF_DATE"


def test_uninstall_user_extension_refuses_missing_or_traversal(tmp_path: Path) -> None:
    user_dir = tmp_path / "user"
    user_dir.mkdir()
    ok_trav, _ = uninstall_user_extension("../outside", user_dir=user_dir)
    assert not ok_trav

    ok_missing, msg = uninstall_user_extension("sys@example.com", user_dir=user_dir)
    assert not ok_missing
    assert "read-only" in msg

    ext = user_dir / "ext1@example.com"
    ext.mkdir()
    ok_rm, _ = uninstall_user_extension("ext1@example.com", user_dir=user_dir)
    assert ok_rm
    assert not ext.exists()


def test_detect_extension_conflicts_warns_only_when_multiple_active() -> None:
    exts = [
        ExtensionInfo(
            uuid="dash-to-dock@micxgx.gmail.com",
            name="Dash to Dock",
            description="",
            version="1",
            enabled=True,
            state="ENABLED",
            scope="user",
            path="/tmp/a",
            has_prefs=True,
        ),
        ExtensionInfo(
            uuid="zorin-taskbar@zorinos.com",
            name="Zorin Taskbar",
            description="",
            version="1",
            enabled=True,
            state="ENABLED",
            scope="system",
            path="/tmp/b",
            has_prefs=True,
        ),
    ]
    warnings = detect_extension_conflicts(exts)
    assert len(warnings) == 1
    assert warnings[0].category == "dock_taskbar"
