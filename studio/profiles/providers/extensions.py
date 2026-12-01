"""GNOME Shell extensions inventory and state provider."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

from studio.profiles.models import DiffEntry
from studio.profiles.providers.gnome import GSettingsBackend


def _detect_gnome_shell_version() -> str:
    if not shutil.which("gnome-shell"):
        return ""
    res = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=5, check=False)
    if res.returncode == 0:
        parts = res.stdout.strip().split()
        if len(parts) >= 3:
            return parts[2]
    return ""


def _list_installed_extensions() -> list[dict[str, Any]]:
    if not shutil.which("gnome-extensions"):
        return []
    res = subprocess.run(["gnome-extensions", "list"], capture_output=True, text=True, timeout=10, check=False)
    if res.returncode != 0:
        return []
    items: list[dict[str, Any]] = []
    home_str = str(Path.home())
    for uuid in [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]:
        info_res = subprocess.run(
            ["gnome-extensions", "info", uuid], capture_output=True, text=True, timeout=5, check=False
        )
        version = ""
        path = ""
        enabled = False
        for line in info_res.stdout.splitlines():
            if line.strip().startswith("Version:"):
                version = line.split(":", 1)[1].strip()
            elif line.strip().startswith("Path:"):
                path = line.split(":", 1)[1].strip()
            elif line.strip().startswith("State:"):
                enabled = "ACTIVE" in line.upper() or "ENABLED" in line.upper()
        scope = "user" if path.startswith(home_str) else "system"
        items.append({"uuid": uuid, "version": version, "scope": scope, "enabled": enabled, "path": path})
    return items


def collect_extensions(backend: GSettingsBackend | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    gs = backend or GSettingsBackend()
    installed = _list_installed_extensions()
    ok_en, _, enabled_list = gs.read_key("org.gnome.shell", "enabled-extensions")
    ok_dis, _, disabled_list = gs.read_key("org.gnome.shell", "disabled-extensions")
    inv = {
        "schema": 1,
        "gnome_version": _detect_gnome_shell_version(),
        "extensions": installed,
    }
    settings = {
        "schema": 1,
        "enabled_extensions": list(enabled_list) if ok_en and isinstance(enabled_list, list) else [],
        "disabled_extensions": list(disabled_list) if ok_dis and isinstance(disabled_list, list) else [],
    }
    return inv, settings


def compare_extensions(
    inv_payload: dict[str, Any],
    settings_payload: dict[str, Any],
    backend: GSettingsBackend | None = None,
) -> list[DiffEntry]:
    current_inv, _ = collect_extensions(backend)
    installed_uuids = {e["uuid"]: e for e in current_inv.get("extensions", [])}
    enabled_set = set(settings_payload.get("enabled_extensions", []))
    diffs: list[DiffEntry] = []

    for ext in inv_payload.get("extensions", []):
        uuid = str(ext.get("uuid", ""))
        if not uuid:
            continue
        cur = installed_uuids.get(uuid)
        if cur is None:
            diffs.append(
                DiffEntry(
                    component="extensions/inventory.json",
                    item_id=f"ext:{uuid}",
                    label=f"Extension: {uuid}",
                    current_value="Not installed",
                    profile_value=f"v{ext.get('version', '?')} ({'enabled' if uuid in enabled_set or ext.get('enabled') else 'disabled'})",
                    status="missing_dependency",
                    detail="Missing GNOME extension; not auto-installed.",
                    selected=False,
                )
            )
            continue
        want_enabled = bool(uuid in enabled_set or ext.get("enabled"))
        is_same = bool(cur.get("enabled")) == want_enabled
        diffs.append(
            DiffEntry(
                component="extensions/settings.json",
                item_id=f"ext:{uuid}",
                label=f"Extension: {uuid}",
                current_value="enabled" if cur.get("enabled") else "disabled",
                profile_value="enabled" if want_enabled else "disabled",
                status="same" if is_same else "risky",
                risky=not is_same,
                detail="Extension state change may affect GNOME Shell stability; requires approval." if not is_same else "",
                selected=False,
            )
        )
    return diffs


def apply_extensions(
    inv_payload: dict[str, Any],
    settings_payload: dict[str, Any],
    selected_ids: set[str],
) -> tuple[list[str], list[str], list[str], dict[str, Any]]:
    """Apply enable/disable state for already-installed selected extensions; never auto-install missing ones."""
    from studio.extensions.manager import disable_extension, enable_extension

    installed = {str(e.get("uuid", "")): e for e in _list_installed_extensions() if e.get("uuid")}
    enabled_set = set(settings_payload.get("enabled_extensions", []))

    succeeded: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []
    previous_states: dict[str, bool] = {}

    for ext in inv_payload.get("extensions", []):
        uuid = str(ext.get("uuid", ""))
        item_id = f"ext:{uuid}"
        if not uuid or item_id not in selected_ids:
            continue
        cur = installed.get(uuid)
        if cur is None:
            skipped.append(item_id)
            continue
        want_enabled = bool(uuid in enabled_set or ext.get("enabled"))
        cur_enabled = bool(cur.get("enabled"))
        if cur_enabled == want_enabled:
            succeeded.append(item_id)
            continue
        previous_states[uuid] = cur_enabled
        ok, _msg = enable_extension(uuid) if want_enabled else disable_extension(uuid)
        if ok:
            succeeded.append(item_id)
        else:
            previous_states.pop(uuid, None)
            failed.append(item_id)

    return succeeded, failed, skipped, {"states": previous_states}
