"""Flatpak application permission inspection and safe user override management."""

from studio.permissions.flatpak import (
    apply_user_override,
    classify_risky_permissions,
    get_app_permissions,
    list_flatpak_apps,
    parse_flatpak_permissions_ini,
    preview_override_change,
    reset_user_overrides,
    validate_flatpak_app_id,
)
from studio.permissions.models import (
    FlatpakAppEntry,
    FlatpakPermissionsSnapshot,
    PermissionChangePreview,
)

__all__ = [
    "FlatpakAppEntry",
    "FlatpakPermissionsSnapshot",
    "PermissionChangePreview",
    "apply_user_override",
    "classify_risky_permissions",
    "get_app_permissions",
    "list_flatpak_apps",
    "parse_flatpak_permissions_ini",
    "preview_override_change",
    "reset_user_overrides",
    "validate_flatpak_app_id",
]
