"""XDG autostart preferences provider (uses Faz 2 xdg_autostart)."""

from __future__ import annotations

from typing import Any

from studio.profiles.models import DiffEntry
from studio.startup.xdg_autostart import (
    create_xdg_autostart_entry,
    list_xdg_autostart_entries,
    set_xdg_autostart_enabled,
)


def collect_startup_preferences() -> dict[str, Any]:
    entries = list_xdg_autostart_entries()
    items: list[dict[str, Any]] = []
    for e in entries:
        if e.broken_symlink:
            continue
        items.append(
            {
                "filename": e.filename,
                "name": e.name,
                "exec_cmd": e.exec_cmd,
                "comment": e.comment,
                "working_dir": e.working_dir,
                "enabled": e.enabled,
                "is_system": e.is_system,
                "has_user_override": e.has_user_override,
                "is_studio_managed": e.is_studio_managed,
                "only_show_in": list(e.only_show_in),
                "not_show_in": list(e.not_show_in),
                "terminal": e.terminal,
                "autostart_delay": e.autostart_delay,
            }
        )
    return {"schema": 1, "entries": items}


def compare_startup_preferences(payload: dict[str, Any]) -> list[DiffEntry]:
    current = {e.filename: e for e in list_xdg_autostart_entries()}
    diffs: list[DiffEntry] = []
    for item in payload.get("entries", []):
        fname = str(item.get("filename", ""))
        if not fname:
            continue
        cur = current.get(fname)
        want_enabled = bool(item.get("enabled", True))
        want_exec = str(item.get("exec_cmd", ""))
        if cur is None:
            diffs.append(
                DiffEntry(
                    component="startup/xdg.json",
                    item_id=f"xdg:{fname}",
                    label=f"Autostart: {item.get('name', fname)}",
                    current_value="Absent",
                    profile_value=f"{'enabled' if want_enabled else 'disabled'} ({want_exec})",
                    status="risky",
                    risky=True,
                    detail="Creates new autostart entry with executable command; requires approval.",
                    selected=False,
                )
            )
            continue
        exec_changed = cur.exec_cmd.strip() != want_exec.strip()
        state_changed = cur.enabled != want_enabled
        if not exec_changed and not state_changed:
            status = "same"
            risky = False
            detail = ""
        elif exec_changed:
            status = "risky"
            risky = True
            detail = "Executable command differs from current entry; requires approval."
        else:
            status = "changed"
            risky = False
            detail = ""
        diffs.append(
            DiffEntry(
                component="startup/xdg.json",
                item_id=f"xdg:{fname}",
                label=f"Autostart: {item.get('name', fname)}",
                current_value="enabled" if cur.enabled else "disabled",
                profile_value="enabled" if want_enabled else "disabled",
                status=status,  # type: ignore[arg-type]
                risky=risky,
                detail=detail,
                selected=(status == "changed"),
            )
        )
    return diffs


def apply_startup_preferences(
    payload: dict[str, Any],
    selected_ids: set[str],
) -> tuple[list[str], list[str], dict[str, Any]]:
    current = {e.filename: e for e in list_xdg_autostart_entries()}
    succeeded: list[str] = []
    failed: list[str] = []
    backup: list[dict[str, Any]] = []

    for item in payload.get("entries", []):
        fname = str(item.get("filename", ""))
        item_id = f"xdg:{fname}"
        if item_id not in selected_ids:
            continue
        cur = current.get(fname)
        want_enabled = bool(item.get("enabled", True))
        try:
            if cur is None:
                created = create_xdg_autostart_entry(
                    str(item.get("name", fname)),
                    str(item.get("exec_cmd", "")),
                    comment=str(item.get("comment", "")),
                    working_dir=str(item.get("working_dir", "")),
                    terminal=bool(item.get("terminal", False)),
                    delay=int(item.get("autostart_delay", 0)),
                )
                backup.append({"filename": created.name, "existed": False})
                succeeded.append(item_id)
            else:
                backup.append({"filename": fname, "existed": True, "enabled": cur.enabled})
                set_xdg_autostart_enabled(cur, want_enabled)
                succeeded.append(item_id)
        except Exception:
            failed.append(item_id)
    return succeeded, failed, {"entries": backup}
