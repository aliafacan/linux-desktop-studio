"""Local presentation primitives for Desktop Studio's GTK3 interface."""

from .components import (
    ActionTile,
    ContextActionMenu,
    EmptyState,
    HardwareCard,
    HistoryChart,
    ManagementRow,
    MasterDetailLayout,
    MetricCard,
    OverflowMenuButton,
    SelectableDriveCard,
    SelectableProfileCard,
    SectionGroup,
    SettingsGroup,
    SettingsRow,
    StatusIndicator,
    StatusRow,
    StudioPageHeader,
    UsageRing,
    content_width_tier,
    format_decimal,
    format_integer,
)
from .notifications import ToastManager

__all__ = [
    "ActionTile", "ContextActionMenu", "EmptyState", "HardwareCard", "HistoryChart", "ManagementRow",
    "MasterDetailLayout", "MetricCard", "OverflowMenuButton", "SelectableDriveCard", "SelectableProfileCard",
    "SectionGroup", "SettingsGroup", "SettingsRow", "StatusIndicator", "StatusRow", "StudioPageHeader",
    "ToastManager", "UsageRing",
    "content_width_tier", "format_decimal", "format_integer",
]
