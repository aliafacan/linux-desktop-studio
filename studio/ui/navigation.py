"""Navigation structure for Desktop Studio."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NavItem:
    key: str
    label_key: str
    icon_name: str
    group_key: str


NAV_GROUPS: tuple[tuple[str, tuple[NavItem, ...]], ...] = (
    (
        "nav_group_general",
        (
            NavItem("overview", "nav_overview", "view-grid-symbolic", "nav_group_general"),
        ),
    ),
    (
        "nav_group_desktop",
        (
            NavItem("icon_settings", "nav_icon_settings", "preferences-desktop-display-symbolic", "nav_group_desktop"),
            NavItem("launchers", "nav_launchers", "application-x-executable-symbolic", "nav_group_desktop"),
            NavItem("layouts", "nav_layouts", "view-paged-symbolic", "nav_group_desktop"),
        ),
    ),
    (
        "nav_group_system",
        (
            NavItem("applications", "nav_applications", "view-app-grid-symbolic", "nav_group_system"),
            NavItem("startup", "nav_startup", "system-run-symbolic", "nav_group_system"),
            NavItem("services", "nav_services", "preferences-system-symbolic", "nav_group_system"),
            NavItem("power", "nav_power", "system-shutdown-symbolic", "nav_group_system"),
            NavItem("diagnostics", "nav_diagnostics", "dialog-information-symbolic", "nav_group_system"),
        ),
    ),
    (
        "nav_group_workspace",
        (
            NavItem("profiles", "nav_profiles", "user-bookmarks-symbolic", "nav_group_workspace"),
            NavItem("history", "nav_history", "document-open-recent-symbolic", "nav_group_workspace"),
        ),
    ),
)

FOOTER_ITEMS: tuple[NavItem, ...] = (
    NavItem("settings", "settings", "emblem-system-symbolic", "footer"),
    NavItem("help", "nav_help", "help-about-symbolic", "footer"),
)

PAGE_ORDER: tuple[str, ...] = (
    "overview",
    "icon_settings",
    "launchers",
    "layouts",
    "applications",
    "startup",
    "services",
    "power",
    "diagnostics",
    "profiles",
    "history",
    "help",
)
