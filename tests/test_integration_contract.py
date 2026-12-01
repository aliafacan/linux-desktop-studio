"""Unit tests for versioned SourceDock CLI/JSON integration contract."""

from __future__ import annotations

import json
import sys

import pytest

from studio.core.commands import run_command
from studio.core.integration import (
    CONTRACT_VERSION,
    MAX_IMPORTED_JSON_BYTES,
    build_integration_capabilities,
    build_sourcedock_install_plan,
    launch_sourcedock_details,
    normalize_page_name,
    parse_sourcedock_json,
)


def test_integration_capabilities_cli_and_page_aliases() -> None:
    res = run_command([sys.executable, "main.py", "--integration-capabilities"])
    assert res.ok
    payload = json.loads(res.stdout)
    assert payload["contract_version"] == CONTRACT_VERSION
    assert "gnome-extensions" in payload["capabilities"]
    assert "system-information" in payload["capabilities"]

    assert normalize_page_name("system-information") == "system_information"
    assert normalize_page_name("desktop-settings") == "desktop_settings"
    assert normalize_page_name("extensions") == "extensions"
    assert normalize_page_name("permissions") == "permissions"
    assert normalize_page_name("maintenance") == "maintenance"


def test_parse_sourcedock_json_enforces_size_and_schema() -> None:
    ok_data = parse_sourcedock_json(json.dumps({"schema": 1, "apps": []}))
    assert ok_data["schema"] == 1

    with pytest.raises(ValueError, match="Unsupported"):
        parse_sourcedock_json(json.dumps({"schema": 99}))

    oversized = b" " * (MAX_IMPORTED_JSON_BYTES + 1)
    with pytest.raises(ValueError, match="exceeds"):
        parse_sourcedock_json(oversized)


def test_sourcedock_graceful_when_absent_and_install_plan(monkeypatch) -> None:
    monkeypatch.setattr("studio.core.app_inventory.find_sourcedock_command", lambda: None)
    ok, msg = launch_sourcedock_details("org.gnome.Calculator.desktop")
    assert not ok
    assert "not installed" in msg.lower()

    plan = build_sourcedock_install_plan(["org.gnome.Calculator.desktop", ""])
    assert plan["schema"] == 1
    assert plan["apps"] == [{"id": "org.gnome.Calculator.desktop"}]
    caps = build_integration_capabilities()
    assert "extensions" in caps["supported_pages"]
