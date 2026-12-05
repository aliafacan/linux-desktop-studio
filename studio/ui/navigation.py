"""Sidebar destinations and their stable CLI page keys."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    key: str
    label_key: str
    icon_name: str
    pages: tuple[str, ...] = ()


NAV_GROUPS = (
    ("nav_group_general", (
        NavItem("overview", "nav_overview", "view-grid-symbolic"),
        NavItem("system_information", "nav_system_info", "computer-symbolic"),
    )),
    ("nav_group_desktop", (
        NavItem("desktop_settings", "nav_desktop_settings", "preferences-system-symbolic"),
        NavItem("desktop_layout", "nav_desktop_layout", "view-paged-symbolic",
                ("icon_settings", "launchers", "layouts")),
        NavItem("extensions", "nav_extensions", "application-x-addon-symbolic"),
    )),
    ("nav_group_system", (
        NavItem("permissions", "nav_permissions", "security-high-symbolic", ("permissions",)),
        NavItem("startup_services", "nav_startup_services", "system-run-symbolic",
                ("startup", "services")),
        NavItem("power", "nav_power", "system-shutdown-symbolic"),
        NavItem("disk_health", "disk_health_title", "drive-harddisk-symbolic"),
        NavItem("maintenance_diagnostics", "nav_maintenance_diagnostics", "utilities-system-monitor-symbolic",
                ("maintenance", "diagnostics")),
    )),
    ("nav_group_workspace", (
        NavItem("profiles", "nav_profiles", "user-bookmarks-symbolic"),
        NavItem("history", "nav_history", "document-open-recent-symbolic"),
    )),
)

FOOTER_ITEMS = (
    NavItem("settings", "settings", "emblem-system-symbolic"),
    NavItem("help", "nav_help", "help-about-symbolic"),
)

DESTINATIONS = tuple(item for _, items in NAV_GROUPS for item in items) + FOOTER_ITEMS
INTERNAL_DESTINATIONS = (
    # Kept out of the sidebar: SourceDock is the supported application manager.
    # The page remains available for old deep links and profile compatibility.
    NavItem("applications", "nav_applications", "view-app-grid-symbolic", ("applications",)),
)
TAB_LABEL_KEYS = {
    "icon_settings": "tab_icons",
    "launchers": "tab_shortcuts",
    "layouts": "tab_layouts",
    "permissions": "tab_permissions",
    "startup": "tab_startup",
    "services": "tab_services",
    "maintenance": "tab_health",
    "diagnostics": "tab_diagnostics",
}
_PAGE_DESTINATIONS = {
    page: item
    for item in (*DESTINATIONS, *INTERNAL_DESTINATIONS)
    for page in (item.pages or (item.key,))
}

# Keep the historical order for callers that pass a page index.
PAGE_ORDER = (
    "overview", "system_information", "desktop_settings", "icon_settings", "launchers",
    "layouts", "extensions", "applications", "startup", "services", "permissions",
    "power", "maintenance", "diagnostics", "profiles", "history", "help", "disk_health",
)


def resolve_destination(page_key: str) -> NavItem | None:
    return _PAGE_DESTINATIONS.get(page_key)
