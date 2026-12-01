"""Data models for Advanced Desktop Settings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DesktopSettingDescriptor:
    setting_id: str
    category: str  # windows | appearance | input | workspaces
    schema: str
    key: str
    value_type: str  # bool | int | float | str | enum
    choices: tuple[str, ...] = ()
    min_value: float | None = None
    max_value: float | None = None


@dataclass(frozen=True)
class DesktopSettingChange:
    setting_id: str
    schema: str
    key: str
    previous_value: Any
    new_value: Any
    verified_value: Any
    ok: bool
    error: str = ""


@dataclass(frozen=True)
class ShortcutConflict:
    accel: str
    ids: tuple[str, ...]
