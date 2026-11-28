"""Verified-path selective settings provider for Zorin tools."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from studio.core.atomic_io import atomic_write_json
from studio.profiles.models import DiffEntry
from studio.profiles.schema import strip_sensitive_fields

# Verified real config paths and whitelisted safe preference keys:
TOOL_SPECS: dict[str, dict[str, Any]] = {
    "tools/desktop-studio.json": {
        "name": "Zorin Desktop Studio",
        "path_fn": lambda: Path.home() / ".config" / "zorin-icon-settings" / "settings.json",
        "allowed_keys": {"language", "theme", "scale", "startup_layout_key"},
    },
    "tools/sourcedock.json": {
        "name": "SourceDock",
        "path_fn": lambda: Path.home() / ".config" / "sourcedock" / "settings.json",
        "allowed_keys": {
            "language",
            "theme",
            "scale",
            "preferred_source",
            "check_updates_on_start",
            "notifications_enabled",
            "detailed_table_default",
            "show_technical_packages",
            "show_operation_details_by_default",
            "update_schedule_native",
            "update_schedule_flatpak",
            "update_schedule_snap",
        },
    },
    "tools/zclone.json": {
        "name": "ZClone",
        "path_fn": lambda: (
            Path(os.environ["XDG_CONFIG_HOME"]) / "zclone" / "settings.json"
            if os.environ.get("XDG_CONFIG_HOME")
            else Path.home() / ".config" / "zclone" / "settings.json"
        ),
        "allowed_keys": {"language", "theme", "scale", "notifications_enabled"},
    },
}


def collect_tool_settings(component: str) -> dict[str, Any] | None:
    spec = TOOL_SPECS.get(component)
    if spec is None:
        return None
    path: Path = spec["path_fn"]()
    if not path.is_file() or path.is_symlink():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(raw, dict):
        return None
    allowed = spec["allowed_keys"]
    filtered = {k: v for k, v in raw.items() if k in allowed}
    return {"schema": 1, "tool": spec["name"], "settings": strip_sensitive_fields(filtered)}


def compare_tool_settings(component: str, payload: dict[str, Any]) -> list[DiffEntry]:
    spec = TOOL_SPECS.get(component)
    if spec is None:
        return []
    current = collect_tool_settings(component) or {"settings": {}}
    cur_map = current.get("settings", {})
    prof_map = strip_sensitive_fields(payload.get("settings", {}))
    allowed = spec["allowed_keys"]
    diffs: list[DiffEntry] = []

    for k, v in prof_map.items():
        if k not in allowed:
            continue
        cur_v = cur_map.get(k)
        status = "same" if cur_v == v else ("added" if k not in cur_map else "changed")
        diffs.append(
            DiffEntry(
                component=component,
                item_id=f"{component}:{k}",
                label=f"{spec['name']} → {k}",
                current_value=repr(cur_v) if k in cur_map else "—",
                profile_value=repr(v),
                status=status,  # type: ignore[arg-type]
                selected=(status in {"changed", "added"}),
            )
        )
    return diffs


def apply_tool_settings(
    component: str,
    payload: dict[str, Any],
    selected_ids: set[str],
) -> tuple[list[str], list[str], dict[str, Any]]:
    spec = TOOL_SPECS.get(component)
    if spec is None:
        return [], [], {}
    path: Path = spec["path_fn"]()
    allowed = spec["allowed_keys"]
    existing: dict[str, Any] = {}
    if path.is_file() and not path.is_symlink():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = dict(loaded)
        except (OSError, ValueError, TypeError):
            existing = {}

    backup = dict(existing)
    succeeded: list[str] = []
    failed: list[str] = []
    prof_map = strip_sensitive_fields(payload.get("settings", {}))
    changed = False

    for k, v in prof_map.items():
        item_id = f"{component}:{k}"
        if item_id not in selected_ids or k not in allowed:
            continue
        existing[k] = v
        changed = True
        succeeded.append(item_id)

    if changed:
        try:
            atomic_write_json(path, existing, mode=0o600)
        except Exception:
            return [], succeeded, {"had_file": path.is_file(), "previous": backup}
    return succeeded, failed, {"had_file": path.is_file(), "previous": backup}
