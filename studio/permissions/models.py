"""Data models for Flatpak Permission Manager."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FlatpakAppEntry:
    app_id: str
    name: str
    installation: str  # user | system
    has_overrides: bool = False


@dataclass(frozen=True)
class FlatpakPermissionsSnapshot:
    app_id: str
    sockets: tuple[str, ...]
    devices: tuple[str, ...]
    filesystems: tuple[str, ...]
    env_vars: dict[str, str]
    has_user_overrides: bool
    risky_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class PermissionChangePreview:
    app_id: str
    argv: tuple[str, ...]
    risky: bool
    risk_reason: str = ""
