"""Data models for GNOME Shell extension management."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExtensionInfo:
    """Installed GNOME Shell extension metadata and runtime state."""

    uuid: str
    name: str
    description: str
    version: str
    enabled: bool
    state: str  # ENABLED, DISABLED, ERROR, OUT_OF_DATE, UNKNOWN
    scope: str  # user | system
    path: str
    has_prefs: bool
    url: str = ""
    shell_versions: tuple[str, ...] = ()
    compatible: bool = True
    error: str = ""
    update_available: bool = False


@dataclass(frozen=True)
class ExtensionCatalogItem:
    """Remote GNOME Extensions catalog search result."""

    uuid: str
    name: str
    description: str
    creator: str
    url: str
    version: str
    shell_versions: tuple[str, ...] = ()
    license: str = ""


@dataclass(frozen=True)
class ExtensionConflictWarning:
    """Advisory warning when two active extensions overlap in responsibility."""

    category: str
    uuids: tuple[str, ...]
    message: str
