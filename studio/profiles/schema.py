"""Schema validation, limits, and sensitive-key filtering for .zdsprofile."""

from __future__ import annotations

import re
from typing import Any

PROFILE_SCHEMA_VERSION = 1
MAX_JSON_DEPTH = 12
MAX_RECORDS = 5000
MAX_STRING_LEN = 32768

COMPONENT_SCHEMAS: dict[str, int] = {
    "gnome/appearance.json": 1,
    "gnome/windows.json": 1,
    "gnome/shortcuts.json": 1,
    "extensions/inventory.json": 1,
    "extensions/settings.json": 1,
    "desktop/layouts.json": 1,
    "desktop/launchers.json": 1,
    "startup/xdg.json": 1,
    "startup/user-services.json": 1,
    "applications/inventory.json": 1,
    "tools/desktop-studio.json": 1,
    "tools/sourcedock.json": 1,
    "tools/zclone.json": 1,
}

CATEGORY_TO_COMPONENTS: dict[str, tuple[str, ...]] = {
    "gnome_appearance": ("gnome/appearance.json",),
    "gnome_windows": ("gnome/windows.json",),
    "shortcuts": ("gnome/shortcuts.json",),
    "extensions": ("extensions/inventory.json", "extensions/settings.json"),
    "layouts": ("desktop/layouts.json", "desktop/launchers.json"),
    "startup": ("startup/xdg.json",),
    "services": ("startup/user-services.json",),
    "applications": ("applications/inventory.json",),
    "tools": ("tools/desktop-studio.json", "tools/sourcedock.json", "tools/zclone.json"),
}

_SENSITIVE_KEY_RE = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|ssh|wifi|psk|vpn|cookie|credential)"
)


class ProfileSchemaError(ValueError):
    """Raised when a profile manifest or component violates schema or safety bounds."""


def is_sensitive_key(key: str) -> bool:
    return bool(_SENSITIVE_KEY_RE.search(key or ""))


def strip_sensitive_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively remove any sensitive keys from a dictionary."""
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if is_sensitive_key(str(k)):
            continue
        if isinstance(v, dict):
            cleaned[k] = strip_sensitive_fields(v)
        else:
            cleaned[k] = v
    return cleaned


def check_json_bounds(value: Any, *, depth: int = 0) -> int:
    """Validate JSON nesting depth, string length, and total record count."""
    if depth > MAX_JSON_DEPTH:
        raise ProfileSchemaError("JSON nesting depth exceeds limit.")
    if isinstance(value, str):
        if len(value) > MAX_STRING_LEN:
            raise ProfileSchemaError("String field exceeds maximum length.")
        return 1
    if isinstance(value, (int, float, bool)) or value is None:
        return 1
    if isinstance(value, list):
        count = 1
        for item in value:
            count += check_json_bounds(item, depth=depth + 1)
            if count > MAX_RECORDS:
                raise ProfileSchemaError("JSON record count exceeds limit.")
        return count
    if isinstance(value, dict):
        count = 1
        for k, v in value.items():
            if not isinstance(k, str) or len(k) > 512:
                raise ProfileSchemaError("Invalid JSON object key.")
            count += check_json_bounds(v, depth=depth + 1)
            if count > MAX_RECORDS:
                raise ProfileSchemaError("JSON record count exceeds limit.")
        return count
    raise ProfileSchemaError(f"Unsupported JSON value type: {type(value).__name__}")


def validate_manifest_dict(raw: Any) -> None:
    if not isinstance(raw, dict):
        raise ProfileSchemaError("Manifest must be a JSON object.")
    check_json_bounds(raw)
    required = ("profile_id", "name", "schema_version", "selected_components", "component_schemas")
    for field_name in required:
        if field_name not in raw:
            raise ProfileSchemaError(f"Missing required manifest field: {field_name}")
    if raw["schema_version"] != PROFILE_SCHEMA_VERSION:
        raise ProfileSchemaError(f"Unsupported profile schema_version: {raw['schema_version']}")
    if not isinstance(raw["profile_id"], str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", raw["profile_id"]):
        raise ProfileSchemaError("Invalid profile_id.")
    if not isinstance(raw["name"], str) or not raw["name"].strip():
        raise ProfileSchemaError("Profile name must be a non-empty string.")
    selected = raw["selected_components"]
    if not isinstance(selected, list) or any(c not in COMPONENT_SCHEMAS for c in selected):
        raise ProfileSchemaError("Invalid selected_components in manifest.")


def validate_component_payload(component: str, raw: Any) -> None:
    if component not in COMPONENT_SCHEMAS:
        raise ProfileSchemaError(f"Unknown profile component: {component}")
    if not isinstance(raw, dict):
        raise ProfileSchemaError(f"Component {component} must be a JSON object.")
    check_json_bounds(raw)
