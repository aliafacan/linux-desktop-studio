"""Selective workspace profile collector (Faz 4)."""

from __future__ import annotations

from datetime import datetime
import os
import re
from typing import Any

from studio.core.app_inventory import detect_distro_info
from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.providers.applications import collect_applications_inventory
from studio.profiles.providers.extensions import _detect_gnome_shell_version, collect_extensions
from studio.profiles.providers.gnome import GSettingsBackend, collect_appearance, collect_windows
from studio.profiles.providers.layouts import collect_layouts_and_launchers
from studio.profiles.providers.services import collect_user_services
from studio.profiles.providers.shortcuts import collect_shortcuts
from studio.profiles.providers.startup import collect_startup_preferences
from studio.profiles.providers.tools import collect_tool_settings
from studio.profiles.schema import CATEGORY_TO_COMPONENTS, COMPONENT_SCHEMAS, PROFILE_SCHEMA_VERSION


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")
    return cleaned[:48] or f"profile-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def collect_profile(
    *,
    name: str,
    description: str = "",
    icon: str = "folder-saved-search-symbolic",
    selected_categories: set[str],
    profile_id: str | None = None,
    gsettings_backend: GSettingsBackend | None = None,
) -> ProfileBundle:
    """Collect ONLY the selected categories into a ProfileBundle."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pid = profile_id or f"{_slugify(name)}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    distro_id, _ = detect_distro_info()
    desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "unknown")
    gnome_ver = _detect_gnome_shell_version()

    components: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    gs = gsettings_backend or GSettingsBackend()

    if "gnome_appearance" in selected_categories:
        components["gnome/appearance.json"] = collect_appearance(gs)
    if "gnome_windows" in selected_categories:
        components["gnome/windows.json"] = collect_windows(gs)
    if "shortcuts" in selected_categories:
        sc = collect_shortcuts(gs)
        components["gnome/shortcuts.json"] = sc
        if sc.get("conflicts"):
            warnings.append(f"Shortcut conflicts detected: {len(sc['conflicts'])}")
    if "extensions" in selected_categories:
        inv, cfg = collect_extensions(gs)
        components["extensions/inventory.json"] = inv
        components["extensions/settings.json"] = cfg
    if "layouts" in selected_categories:
        lay, lnch = collect_layouts_and_launchers()
        components["desktop/layouts.json"] = lay
        components["desktop/launchers.json"] = lnch
    if "startup" in selected_categories:
        components["startup/xdg.json"] = collect_startup_preferences()
    if "services" in selected_categories:
        components["startup/user-services.json"] = collect_user_services()
    if "applications" in selected_categories:
        components["applications/inventory.json"] = collect_applications_inventory()
    if "tools" in selected_categories:
        for comp in CATEGORY_TO_COMPONENTS["tools"]:
            payload = collect_tool_settings(comp)
            if payload is not None:
                components[comp] = payload
            else:
                warnings.append(f"Tool settings not found on disk: {comp}")

    selected_components = tuple(sorted(components.keys()))
    manifest = ProfileManifest(
        profile_id=pid,
        name=name.strip() or "Profile",
        description=description.strip(),
        icon=icon.strip() or "folder-saved-search-symbolic",
        created_at=now,
        updated_at=now,
        schema_version=PROFILE_SCHEMA_VERSION,
        app_version="2.1.0",
        source_distro=distro_id,
        desktop_env=desktop_env,
        gnome_version=gnome_ver,
        selected_components=selected_components,
        component_schemas={c: COMPONENT_SCHEMAS[c] for c in selected_components},
    )
    return ProfileBundle(manifest=manifest, components=components, warnings=warnings)
