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
from .management import ColumnHeader, ManagementColumn, ManagementList, bind_row_context_menu, copy_to_clipboard
from .notifications import ToastManager

__all__ = [
    "ActionTile", "ColumnHeader", "ContextActionMenu", "EmptyState", "HardwareCard", "HistoryChart", "ManagementColumn", "ManagementList", "ManagementRow",
    "MasterDetailLayout", "MetricCard", "OverflowMenuButton", "SelectableDriveCard", "SelectableProfileCard",
    "SectionGroup", "SettingsGroup", "SettingsRow", "StatusIndicator", "StatusRow", "StudioPageHeader",
    "ToastManager", "UsageRing",
    "bind_row_context_menu", "content_width_tier", "copy_to_clipboard", "format_decimal", "format_integer",
]
