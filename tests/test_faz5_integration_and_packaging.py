from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import main
from constants import APP_VERSION
from preferences import AppPreferences
from studio.core import app_inventory


def test_main_integration_capabilities_cli(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", "--integration-capabilities"])
    assert main.main() == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["app"] == "zorin-desktop-studio"
    assert data["version"] == APP_VERSION
    assert data["contract_version"] >= 1
    assert "workspace-profiles" in data["capabilities"]


def test_sourcedock_detection_deb_flatpak_and_absent(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/sourcedock" if cmd == "sourcedock" else None)
    assert app_inventory.find_sourcedock_command() == ["/usr/bin/sourcedock"]

    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/flatpak" if cmd == "flatpak" else None)
    monkeypatch.setattr(Path, "is_file", lambda self: False)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="dev.aliafacan.sourcedock", stderr=""),
    )
    assert app_inventory.find_sourcedock_command() == ["flatpak", "run", "dev.aliafacan.sourcedock"]

    monkeypatch.setattr("shutil.which", lambda cmd: None)
    assert app_inventory.find_sourcedock_command() is None

    inv_file = tmp_path / "inv.json"
    inv_file.write_text('{"schema": 1, "applications": []}', encoding="utf-8")
    assert app_inventory.restore_app_list_in_sourcedock(inv_file) is False
