"""Desktop layouts, launchers, and watcher preferences provider (preserves layouts.json)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from autostart import AutostartManager, WatcherAutostartManager
from desktop_entries import DesktopEntryStore
from desktop_layouts import DesktopLayoutService
from layout_store import LayoutStore
from preferences import PreferencesStore
from studio.core.atomic_io import atomic_write_text, safe_resolve_under
from studio.profiles.models import DiffEntry


def _validate_desktop_filename(name: str) -> str:
    cleaned = Path(name).name
    if not cleaned or cleaned != name or ".." in name or "/" in name or "\\" in name:
        raise ValueError(f"Unsafe desktop filename: {name}")
    return cleaned


def collect_layouts_and_launchers() -> tuple[dict[str, Any], dict[str, Any]]:
    layout_store = LayoutStore()
    prefs = PreferencesStore().load()
    autostart_mgr = AutostartManager()
    watcher_mgr = WatcherAutostartManager()

    records = [asdict(r) for r in layout_store.load_all()]
    active_positions: dict[str, str] = {}
    try:
        active_positions = DesktopLayoutService().capture_current_layout().layout
    except Exception:
        active_positions = {}

    layouts_payload = {
        "schema": 1,
        "records": records,
        "active_positions": active_positions,
        "startup_layout_key": prefs.startup_layout_key,
        "autoload_enabled": autostart_mgr.is_enabled(),
        "watcher_enabled": watcher_mgr.is_enabled(),
    }

    entry_store = DesktopEntryStore()
    launchers: list[dict[str, Any]] = []
    for entry in entry_store.list_entries():
        launchers.append(
            {
                "file_name": entry.file_name,
                "display_name": entry.display_name,
                "icon": entry.icon,
                "exec_command": entry.exec_command,
                "comment": entry.comment,
            }
        )
    launchers_payload = {"schema": 1, "launchers": launchers}
    return layouts_payload, launchers_payload


def compare_layouts(layouts_payload: dict[str, Any], launchers_payload: dict[str, Any]) -> list[DiffEntry]:
    existing_keys = {r.key for r in LayoutStore().load_all()}
    diffs: list[DiffEntry] = []

    for rec in layouts_payload.get("records", []):
        key = str(rec.get("key", ""))
        name = str(rec.get("name", key))
        conflict = key in existing_keys
        diffs.append(
            DiffEntry(
                component="desktop/layouts.json",
                item_id=f"layout:{key}",
                label=f"Layout: {name}",
                current_value="Exists" if conflict else "Absent",
                profile_value=f"{rec.get('item_count', 0)} items",
                status="changed" if conflict else "added",
                detail="Layout key already exists; merge/rename/replace options apply." if conflict else "",
                selected=True,
            )
        )

    desktop_dir = DesktopLayoutService().desktop_dir
    for launcher in launchers_payload.get("launchers", []):
        fname = str(launcher.get("file_name", ""))
        try:
            safe_name = _validate_desktop_filename(fname)
        except ValueError as exc:
            diffs.append(
                DiffEntry(
                    component="desktop/launchers.json",
                    item_id=f"launcher:{fname}",
                    label=f"Launcher: {fname}",
                    current_value="—",
                    profile_value=str(launcher.get("exec_command", "")),
                    status="incompatible",
                    detail=str(exc),
                    selected=False,
                )
            )
            continue
        exists = (desktop_dir / safe_name).exists()
        diffs.append(
            DiffEntry(
                component="desktop/launchers.json",
                item_id=f"launcher:{safe_name}",
                label=f"Launcher: {launcher.get('display_name', safe_name)}",
                current_value="Exists" if exists else "Missing on Desktop",
                profile_value=str(launcher.get("exec_command", "")),
                status="risky",
                risky=True,
                detail="Executable desktop launcher; requires explicit approval.",
                selected=False,
            )
        )
    return diffs


def apply_layouts(
    layouts_payload: dict[str, Any],
    launchers_payload: dict[str, Any],
    selected_ids: set[str],
    *,
    conflict_mode: str = "rename",  # "rename" | "replace" | "skip"
) -> tuple[list[str], list[str], dict[str, Any]]:
    layout_store = LayoutStore()
    existing_keys = {r.key for r in layout_store.load_all()}
    succeeded: list[str] = []
    failed: list[str] = []
    backup_keys: list[str] = []

    for rec in layouts_payload.get("records", []):
        key = str(rec.get("key", ""))
        item_id = f"layout:{key}"
        if item_id not in selected_ids:
            continue
        name = str(rec.get("name", key))
        layout_map = rec.get("layout", {})
        if not isinstance(layout_map, dict):
            failed.append(item_id)
            continue
        if key in existing_keys and conflict_mode == "skip":
            continue
        if key in existing_keys and conflict_mode == "replace":
            backup_keys.append(key)
            layout_store.delete_layout(key)
        saved = layout_store.save_layout(name, {str(k): str(v) for k, v in layout_map.items()})
        succeeded.append(f"layout:{saved.key}")

    desktop_dir = DesktopLayoutService().desktop_dir
    for launcher in launchers_payload.get("launchers", []):
        fname = str(launcher.get("file_name", ""))
        item_id = f"launcher:{fname}"
        if item_id not in selected_ids:
            continue
        try:
            safe_name = _validate_desktop_filename(fname)
            target = safe_resolve_under(desktop_dir, desktop_dir / safe_name)
            content = "\n".join(
                [
                    "[Desktop Entry]",
                    "Type=Application",
                    f"Name={launcher.get('display_name', safe_name)}",
                    f"Icon={launcher.get('icon', '')}",
                    f"Exec={launcher.get('exec_command', '')}",
                    f"Comment={launcher.get('comment', '')}",
                ]
            ) + "\n"
            atomic_write_text(target, content, mode=0o755)
            succeeded.append(item_id)
        except Exception:
            failed.append(item_id)

    return succeeded, failed, {"created_or_replaced_keys": backup_keys}
