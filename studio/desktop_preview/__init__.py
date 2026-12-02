"""Desktop environment preview, wallpaper/icon discovery, and XDG Portal integration."""

from .preview_service import (
    DesktopEnvironmentPreview,
    DesktopItem,
    capture_portal_screenshot,
    collect_desktop_preview_context,
    probe_portal_capabilities,
)

__all__ = [
    "DesktopEnvironmentPreview",
    "DesktopItem",
    "capture_portal_screenshot",
    "collect_desktop_preview_context",
    "probe_portal_capabilities",
]
