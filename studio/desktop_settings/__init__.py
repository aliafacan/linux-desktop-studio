"""Safe, capability-gated GNOME/GSettings desktop settings service."""

from studio.desktop_settings.models import (
    DesktopSettingChange,
    DesktopSettingDescriptor,
    ShortcutConflict,
)
from studio.desktop_settings.service import (
    DESKTOP_SETTINGS_CATALOG,
    DesktopSettingsService,
    detect_shortcut_conflicts,
)

__all__ = [
    "DESKTOP_SETTINGS_CATALOG",
    "DesktopSettingChange",
    "DesktopSettingDescriptor",
    "DesktopSettingsService",
    "ShortcutConflict",
    "detect_shortcut_conflicts",
]
