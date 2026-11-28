"""GNOME keyboard shortcuts and relocatable custom keybindings provider."""

from __future__ import annotations

from typing import Any

from studio.profiles.models import DiffEntry
from studio.profiles.providers.gnome import GSettingsBackend

SHORTCUT_SCHEMAS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "org.gnome.desktop.wm.keybindings",
        ("switch-applications", "switch-windows", "close", "maximize", "minimize", "show-desktop"),
    ),
    (
        "org.gnome.settings-daemon.plugins.media-keys",
        ("home", "www", "terminal", "screenshot", "custom-keybindings"),
    ),
)
CUSTOM_KEYBINDING_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"


def detect_shortcut_conflicts(shortcuts_payload: dict[str, Any]) -> list[str]:
    """Detect duplicate accelerator bindings across standard and custom shortcuts."""
    seen: dict[str, list[str]] = {}
    for entry in shortcuts_payload.get("bindings", []):
        val = entry.get("value")
        if isinstance(val, list):
            for accel in val:
                if isinstance(accel, str) and accel and accel != "disabled":
                    seen.setdefault(accel, []).append(f"{entry.get('schema')}.{entry.get('key')}")
    for custom in shortcuts_payload.get("custom", []):
        binding = str(custom.get("binding", ""))
        if binding and binding != "disabled":
            seen.setdefault(binding, []).append(f"custom:{custom.get('name')}")
    return [f"{accel}: {', '.join(owners)}" for accel, owners in seen.items() if len(owners) > 1]


def collect_shortcuts(backend: GSettingsBackend | None = None) -> dict[str, Any]:
    gs = backend or GSettingsBackend()
    bindings: list[dict[str, Any]] = []
    custom_list: list[dict[str, Any]] = []
    custom_paths: list[str] = []

    for schema_id, keys in SHORTCUT_SCHEMAS:
        for key in keys:
            ok, vtype, val = gs.read_key(schema_id, key)
            if not ok:
                continue
            if key == "custom-keybindings" and isinstance(val, list):
                custom_paths = [str(p) for p in val]
            bindings.append({"schema": schema_id, "key": key, "type": vtype, "value": val})

    for path in custom_paths:
        ok_n, _, name = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "name", path=path)
        ok_b, _, binding = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "binding", path=path)
        ok_c, _, command = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "command", path=path)
        if ok_n or ok_b or ok_c:
            custom_list.append(
                {
                    "path": path,
                    "name": str(name or ""),
                    "binding": str(binding or ""),
                    "command": str(command or ""),
                }
            )

    payload = {"schema": 1, "bindings": bindings, "custom": custom_list}
    payload["conflicts"] = detect_shortcut_conflicts(payload)
    return payload


def compare_shortcuts(payload: dict[str, Any], backend: GSettingsBackend | None = None) -> list[DiffEntry]:
    gs = backend or GSettingsBackend()
    diffs: list[DiffEntry] = []
    for entry in payload.get("bindings", []):
        schema_id = str(entry.get("schema", ""))
        key = str(entry.get("key", ""))
        vtype = str(entry.get("type", ""))
        pval = entry.get("value")
        compat, reason = gs.check_key_compatibility(schema_id, key, vtype, pval)
        ok, _, cur_val = gs.read_key(schema_id, key)
        if compat != "ok":
            diffs.append(
                DiffEntry(
                    component="gnome/shortcuts.json",
                    item_id=f"{schema_id}.{key}",
                    label=f"{schema_id} → {key}",
                    current_value=repr(cur_val) if ok else "—",
                    profile_value=repr(pval),
                    status=compat,  # type: ignore[arg-type]
                    detail=reason,
                    selected=False,
                )
            )
            continue
        status = "same" if cur_val == pval else "changed"
        diffs.append(
            DiffEntry(
                component="gnome/shortcuts.json",
                item_id=f"{schema_id}.{key}",
                label=f"{schema_id} → {key}",
                current_value=repr(cur_val),
                profile_value=repr(pval),
                status=status,  # type: ignore[arg-type]
                selected=(status == "changed"),
            )
        )

    for custom in payload.get("custom", []):
        path = str(custom.get("path", ""))
        cmd = str(custom.get("command", ""))
        ok_c, _, cur_cmd = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "command", path=path)
        ok_b, _, cur_bind = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "binding", path=path)
        cur_repr = f"{cur_bind} -> {cur_cmd}" if (ok_c or ok_b) else "—"
        prof_repr = f"{custom.get('binding', '')} -> {cmd}"
        is_same = ok_c and ok_b and str(cur_cmd) == cmd and str(cur_bind) == str(custom.get("binding", ""))
        diffs.append(
            DiffEntry(
                component="gnome/shortcuts.json",
                item_id=f"custom:{path}",
                label=f"Custom Shortcut: {custom.get('name', path)}",
                current_value=cur_repr,
                profile_value=prof_repr,
                status="same" if is_same else "risky",
                risky=not is_same,
                detail="Contains executable command; requires explicit approval." if not is_same else "",
                selected=False,
            )
        )
    return diffs


def apply_shortcuts(
    payload: dict[str, Any],
    selected_ids: set[str],
    backend: GSettingsBackend | None = None,
) -> tuple[list[str], list[str], dict[str, Any]]:
    gs = backend or GSettingsBackend()
    succeeded: list[str] = []
    failed: list[str] = []
    backup_bindings: list[dict[str, Any]] = []
    backup_custom: list[dict[str, Any]] = []

    for entry in payload.get("bindings", []):
        schema_id = str(entry.get("schema", ""))
        key = str(entry.get("key", ""))
        vtype = str(entry.get("type", ""))
        pval = entry.get("value")
        item_id = f"{schema_id}.{key}"
        if item_id not in selected_ids:
            continue
        ok, cur_type, cur_val = gs.read_key(schema_id, key)
        if ok:
            backup_bindings.append({"schema": schema_id, "key": key, "type": cur_type, "value": cur_val})
        try:
            gs.write_key(schema_id, key, vtype, pval)
            succeeded.append(item_id)
        except Exception:
            failed.append(item_id)

    for custom in payload.get("custom", []):
        path = str(custom.get("path", ""))
        item_id = f"custom:{path}"
        if item_id not in selected_ids:
            continue
        ok_n, _, cur_n = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "name", path=path)
        ok_b, _, cur_b = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "binding", path=path)
        ok_c, _, cur_c = gs.read_key(CUSTOM_KEYBINDING_SCHEMA, "command", path=path)
        if ok_n or ok_b or ok_c:
            backup_custom.append({"path": path, "name": cur_n or "", "binding": cur_b or "", "command": cur_c or ""})
        try:
            gs.write_key(CUSTOM_KEYBINDING_SCHEMA, "name", "s", str(custom.get("name", "")), path=path)
            gs.write_key(CUSTOM_KEYBINDING_SCHEMA, "binding", "s", str(custom.get("binding", "")), path=path)
            gs.write_key(CUSTOM_KEYBINDING_SCHEMA, "command", "s", str(custom.get("command", "")), path=path)
            succeeded.append(item_id)
        except Exception:
            failed.append(item_id)

    return succeeded, failed, {"bindings": backup_bindings, "custom": backup_custom}
