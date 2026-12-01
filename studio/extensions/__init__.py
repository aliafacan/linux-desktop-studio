"""General GNOME Shell extension management package."""

from studio.extensions.manager import (
    detect_extension_conflicts,
    disable_extension,
    enable_extension,
    install_extension_archive,
    install_extension_by_uuid,
    list_installed_extensions,
    open_extension_prefs,
    search_extensions,
    uninstall_user_extension,
)
from studio.extensions.models import (
    ExtensionCatalogItem,
    ExtensionConflictWarning,
    ExtensionInfo,
)

__all__ = [
    "ExtensionCatalogItem",
    "ExtensionConflictWarning",
    "ExtensionInfo",
    "detect_extension_conflicts",
    "disable_extension",
    "enable_extension",
    "install_extension_archive",
    "install_extension_by_uuid",
    "list_installed_extensions",
    "open_extension_prefs",
    "search_extensions",
    "uninstall_user_extension",
]
