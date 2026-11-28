"""SourceDock schema:1 compatible application inventory provider (read-only)."""

from __future__ import annotations

import json
from typing import Any

from studio.core.app_inventory import AppInventoryService, detect_distro_info, export_inventory_json
from studio.profiles.models import DiffEntry
from studio.startup.xdg_autostart import list_xdg_autostart_entries


def collect_applications_inventory(service: AppInventoryService | None = None) -> dict[str, Any]:
    svc = service or AppInventoryService()
    snap = svc.load_snapshot()
    auto_names = {e.filename for e in list_xdg_autostart_entries() if e.enabled}
    raw = export_inventory_json(snap.applications, autostart_desktop_names=auto_names)
    return json.loads(raw)


def compare_applications_inventory(
    payload: dict[str, Any],
    service: AppInventoryService | None = None,
) -> list[DiffEntry]:
    svc = service or AppInventoryService()
    current_snap = svc.load_snapshot()
    target_distro, target_mgr = detect_distro_info()
    source_distro = str(payload.get("distro", ""))
    source_mgr = str(payload.get("native_manager", ""))
    same_distro = bool(source_distro and source_distro == target_distro and source_mgr == target_mgr)

    installed_map = {(a.source, a.package_name or a.id): a for a in current_snap.applications}
    diffs: list[DiffEntry] = []

    for rec in payload.get("applications", []):
        source = str(rec.get("source", ""))
        pkg = str(rec.get("package", ""))
        name = str(rec.get("name", pkg))
        ver = str(rec.get("version", ""))
        cur = installed_map.get((source, pkg))
        if cur is not None:
            if cur.version == ver or not ver:
                status = "same"
                detail = ""
            else:
                status = "changed"
                detail = f"Version differs (installed={cur.version}, profile={ver})."
            diffs.append(
                DiffEntry(
                    component="applications/inventory.json",
                    item_id=f"app:{source}:{pkg}",
                    label=f"{name} ({source})",
                    current_value=cur.version or "installed",
                    profile_value=ver or "installed",
                    status=status,  # type: ignore[arg-type]
                    detail=detail,
                    selected=False,
                )
            )
            continue

        # Cross-distro safety: APT/native packages on different distros are NOT assumed compatible
        if source in {"apt", "dnf", "pacman", "zypper"} and not same_distro:
            status = "incompatible"
            detail = f"Native {source} package from {source_distro or 'unknown'}; target is {target_distro}."
        elif source in {"appimage", "portable"}:
            status = "unsupported"
            detail = "Local/portable app cannot be auto-installed by profile."
        else:
            status = "missing_dependency"
            detail = "Missing application; hand off installation plan to SourceDock."
        diffs.append(
            DiffEntry(
                component="applications/inventory.json",
                item_id=f"app:{source}:{pkg}",
                label=f"{name} ({source})",
                current_value="Not installed",
                profile_value=ver or "required",
                status=status,  # type: ignore[arg-type]
                detail=detail,
                selected=False,
            )
        )
    return diffs
