"""Data models for Workspace Profiles (.zdsprofile)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

DiffStatus = Literal[
    "same",
    "changed",
    "added",
    "missing_dependency",
    "incompatible",
    "unsupported",
    "risky",
    "excluded",
    "unknown",
]


@dataclass(frozen=True)
class ProfileManifest:
    profile_id: str
    name: str
    description: str
    icon: str
    created_at: str
    updated_at: str
    schema_version: int
    app_version: str
    source_distro: str
    desktop_env: str
    gnome_version: str
    selected_components: tuple[str, ...]
    component_schemas: dict[str, int]
    integrity: dict[str, str] = field(default_factory=dict)


@dataclass
class ProfileBundle:
    manifest: ProfileManifest
    components: dict[str, dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


@dataclass
class DiffEntry:
    component: str
    item_id: str
    label: str
    current_value: str
    profile_value: str
    status: DiffStatus
    risky: bool = False
    detail: str = ""
    selected: bool = True


@dataclass(frozen=True)
class RollbackPoint:
    rollback_id: str
    created_at: str
    profile_id: str
    profile_name: str
    snapshot_path: str
    components: tuple[str, ...]


@dataclass(frozen=True)
class RestoreReport:
    succeeded: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    rolled_back: tuple[str, ...] = ()
    non_rollbackable: tuple[str, ...] = ()
    rollback_id: str = ""
    warnings: tuple[str, ...] = ()
