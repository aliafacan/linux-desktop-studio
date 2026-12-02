"""Versioned CLI/JSON integration contract between Zorin Desktop Studio (MIT) and SourceDock (GPL-3.0)."""

from __future__ import annotations

import json
from typing import Any

from constants import APP_VERSION
from studio.core.commands import which_binary
from studio.core.sourcedock_launch import SourceDockLauncher

CONTRACT_VERSION = 2
MAX_IMPORTED_JSON_BYTES = 1024 * 1024  # 1 MiB

PAGE_ALIASES: dict[str, str] = {
    "overview": "overview",
    "icon_settings": "icon_settings",
    "icons": "icon_settings",
    "launchers": "launchers",
    "layouts": "layouts",
    "applications": "applications",
    "startup": "startup",
    "services": "services",
    "power": "power",
    "extensions": "extensions",
    "system-information": "system_information",
    "system_information": "system_information",
    "desktop-settings": "desktop_settings",
    "desktop_settings": "desktop_settings",
    "permissions": "permissions",
    "maintenance": "maintenance",
    "diagnostics": "diagnostics",
    "profiles": "profiles",
    "history": "history",
    "settings": "settings",
    "help": "help",
    "disk-health": "disk_health",
    "disk_health": "disk_health",
}

CAPABILITIES: tuple[str, ...] = (
    "icon-settings",
    "desktop-launchers",
    "desktop-layouts",
    "startup-manager",
    "systemd-user-services",
    "diagnostics",
    "workspace-profiles",
    "inventory-export",
    "power-management",
    "gnome-extensions",
    "system-information",
    "desktop-settings",
    "flatpak-permissions",
    "system-maintenance",
    "disk-health",
)


def normalize_page_name(page: str | None) -> str:
    if not page:
        return "overview"
    key = page.strip().lower()
    return PAGE_ALIASES.get(key, page.strip())


def build_integration_capabilities() -> dict[str, Any]:
    return {
        "app": "zorin-desktop-studio",
        "version": APP_VERSION,
        "contract_version": CONTRACT_VERSION,
        "capabilities": list(CAPABILITIES),
        "supported_pages": sorted(set(PAGE_ALIASES.values())),
        "profile_schema": 1,
        "inventory_schema": 1,
    }


def parse_sourcedock_json(raw: bytes | str, *, expected_schema: int = 1) -> dict[str, Any]:
    """Validate size (<= 1 MiB) and schema version of JSON imported from SourceDock."""
    raw_bytes = raw.encode("utf-8") if isinstance(raw, str) else raw
    if len(raw_bytes) > MAX_IMPORTED_JSON_BYTES:
        raise ValueError(f"Imported SourceDock JSON exceeds {MAX_IMPORTED_JSON_BYTES} bytes")
    data = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Imported SourceDock JSON must be an object")
    schema = data.get("schema")
    if schema != expected_schema:
        raise ValueError(f"Unsupported SourceDock JSON schema: {schema!r} (expected {expected_schema})")
    return data


def find_sourcedock_binary() -> str | None:
    for candidate in ("sourcedock", "zorin-sourcedock"):
        resolved = which_binary(candidate)
        if resolved:
            return resolved
    return None


def launch_sourcedock_details(desktop_id: str) -> tuple[bool, str]:
    result = SourceDockLauncher().launch("details", desktop_id)
    return result.ok, result.message


def launch_sourcedock_updates() -> tuple[bool, str]:
    result = SourceDockLauncher().launch("updates")
    return result.ok, result.message


def build_sourcedock_install_plan(app_ids: list[str]) -> dict[str, Any]:
    """Produce a schema-1 JSON install plan for SourceDock `--restore-app-list`."""
    cleaned = [str(aid).strip() for aid in app_ids if str(aid).strip()]
    return {
        "schema": 1,
        "source": "zorin-desktop-studio",
        "source_version": APP_VERSION,
        "apps": [{"id": aid} for aid in cleaned],
    }
