"""Profile-to-target diff aggregator (Faz 4)."""

from __future__ import annotations

from studio.profiles.models import DiffEntry, ProfileBundle
from studio.profiles.providers.applications import compare_applications_inventory
from studio.profiles.providers.extensions import compare_extensions
from studio.profiles.providers.gnome import GSettingsBackend, compare_gnome_component
from studio.profiles.providers.layouts import compare_layouts
from studio.profiles.providers.services import compare_user_services
from studio.profiles.providers.shortcuts import compare_shortcuts
from studio.profiles.providers.startup import compare_startup_preferences
from studio.profiles.providers.tools import compare_tool_settings


def compare_profile_with_system(
    bundle: ProfileBundle,
    *,
    gsettings_backend: GSettingsBackend | None = None,
) -> list[DiffEntry]:
    """Compare every component in `bundle` with the active system without mutating anything."""
    gs = gsettings_backend or GSettingsBackend()
    diffs: list[DiffEntry] = []
    comps = bundle.components

    if "gnome/appearance.json" in comps:
        diffs.extend(compare_gnome_component("gnome/appearance.json", comps["gnome/appearance.json"], gs))
    if "gnome/windows.json" in comps:
        diffs.extend(compare_gnome_component("gnome/windows.json", comps["gnome/windows.json"], gs))
    if "gnome/shortcuts.json" in comps:
        diffs.extend(compare_shortcuts(comps["gnome/shortcuts.json"], gs))
    if "extensions/inventory.json" in comps or "extensions/settings.json" in comps:
        diffs.extend(
            compare_extensions(
                comps.get("extensions/inventory.json", {}),
                comps.get("extensions/settings.json", {}),
                gs,
            )
        )
    if "desktop/layouts.json" in comps or "desktop/launchers.json" in comps:
        diffs.extend(
            compare_layouts(
                comps.get("desktop/layouts.json", {}),
                comps.get("desktop/launchers.json", {}),
            )
        )
    if "startup/xdg.json" in comps:
        diffs.extend(compare_startup_preferences(comps["startup/xdg.json"]))
    if "startup/user-services.json" in comps:
        diffs.extend(compare_user_services(comps["startup/user-services.json"]))
    if "applications/inventory.json" in comps:
        diffs.extend(compare_applications_inventory(comps["applications/inventory.json"]))
    for tool_comp in ("tools/desktop-studio.json", "tools/sourcedock.json", "tools/zclone.json"):
        if tool_comp in comps:
            diffs.extend(compare_tool_settings(tool_comp, comps[tool_comp]))

    return diffs
