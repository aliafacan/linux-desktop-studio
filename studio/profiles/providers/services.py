"""Systemd user service preferences provider (uses Faz 3 systemd_user)."""

from __future__ import annotations

from typing import Any

from studio.profiles.models import DiffEntry
from studio.startup.systemd_user import can_mutate_unit, list_systemd_units, run_user_unit_action


def collect_user_services() -> dict[str, Any]:
    units = list_systemd_units(scope="user", include_details=False)
    items: list[dict[str, Any]] = []
    for u in units:
        if u.unit_type not in {"service", "timer"}:
            continue
        items.append(
            {
                "name": u.name,
                "unit_type": u.unit_type,
                "unit_file_state": u.unit_file_state,
                "active_state": u.active_state,
                "is_critical_gnome": u.is_critical_gnome,
                "autostart_desktop_source": u.autostart_desktop_source,
            }
        )
    return {"schema": 1, "units": items}


def compare_user_services(payload: dict[str, Any]) -> list[DiffEntry]:
    current = {u.name: u for u in list_systemd_units(scope="user", include_details=False)}
    diffs: list[DiffEntry] = []
    for item in payload.get("units", []):
        name = str(item.get("name", ""))
        want_state = str(item.get("unit_file_state", ""))
        if not name or want_state not in {"enabled", "disabled"}:
            continue
        cur = current.get(name)
        if cur is None:
            diffs.append(
                DiffEntry(
                    component="startup/user-services.json",
                    item_id=f"svc:{name}",
                    label=f"User Unit: {name}",
                    current_value="Missing",
                    profile_value=want_state,
                    status="missing_dependency",
                    detail="Unit not found on target system; unit files are not auto-restored.",
                    selected=False,
                )
            )
            continue
        mutable, reason = can_mutate_unit(cur)
        if not mutable:
            diffs.append(
                DiffEntry(
                    component="startup/user-services.json",
                    item_id=f"svc:{name}",
                    label=f"User Unit: {name}",
                    current_value=cur.unit_file_state,
                    profile_value=want_state,
                    status="unsupported",
                    detail=f"Read-only or protected unit ({reason}).",
                    selected=False,
                )
            )
            continue
        is_same = cur.unit_file_state == want_state
        diffs.append(
            DiffEntry(
                component="startup/user-services.json",
                item_id=f"svc:{name}",
                label=f"User Unit: {name}",
                current_value=cur.unit_file_state,
                profile_value=want_state,
                status="same" if is_same else "risky",
                risky=not is_same,
                detail="Service enable/disable requires explicit approval (never auto-started)." if not is_same else "",
                selected=False,
            )
        )
    return diffs


def apply_user_services(
    payload: dict[str, Any],
    selected_ids: set[str],
) -> tuple[list[str], list[str], dict[str, Any]]:
    current = {u.name: u for u in list_systemd_units(scope="user", include_details=False)}
    succeeded: list[str] = []
    failed: list[str] = []
    backup: list[dict[str, str]] = []

    for item in payload.get("units", []):
        name = str(item.get("name", ""))
        item_id = f"svc:{name}"
        if item_id not in selected_ids:
            continue
        want_state = str(item.get("unit_file_state", ""))
        cur = current.get(name)
        if cur is None or want_state not in {"enabled", "disabled"}:
            failed.append(item_id)
            continue
        backup.append({"name": name, "unit_file_state": cur.unit_file_state})
        try:
            action = "enable" if want_state == "enabled" else "disable"
            run_user_unit_action(cur, action)
            succeeded.append(item_id)
        except Exception:
            failed.append(item_id)
    return succeeded, failed, {"units": backup}
