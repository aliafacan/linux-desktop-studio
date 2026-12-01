from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    name: str
    icon: str
    active: bool


@dataclass(frozen=True)
class WorkspaceEntry:
    name: str
    meta: str
    icon: str
    is_dir: bool = False


SERVICES = (
    Service("Zorin Connect", "network-workgroup-symbolic", True),
    Service("SourceDock Update Monitor", "software-update-available-symbolic", True),
    Service("USB/Serial Bridge", "drive-removable-media-symbolic", False),
)

PAGE_KEYS = (
    "overview",
    "services",
    "workspace",
    "progress",
    "compact",
    "settings",
    "detail",
    "empty",
    "error",
    "confirm",
)

STATE_KEYS = ("normal", "loading", "empty", "error", "success")

SAMPLE_LOCAL_ENTRIES = (
    WorkspaceEntry("Belgeler", "124 öğe · 420 MB", "folder-symbolic", True),
    WorkspaceEntry("Projeler", "18 öğe · 1.4 GB", "folder-symbolic", True),
    WorkspaceEntry("yedek-rapor-2026.pdf", "4.2 MB · PDF", "application-x-executable-symbolic", False),
)

SAMPLE_REMOTE_ENTRIES = (
    WorkspaceEntry("gdrive:Arşiv", "Senkron · 18.4 GB", "network-server-symbolic", True),
    WorkspaceEntry("gdrive:Belgeler", "Güncel · 420 MB", "folder-symbolic", True),
    WorkspaceEntry("sunucu-ayar-yedek.tar.gz", "12.8 MB · Arşiv", "package-x-generic-symbolic", False),
)
