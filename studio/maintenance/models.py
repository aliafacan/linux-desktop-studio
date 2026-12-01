"""Data models for System Maintenance & Health Center."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CleanupCandidate:
    candidate_id: str
    owner_app: str
    title: str
    paths: tuple[str, ...]
    file_count: int
    estimated_bytes: int
    risk_level: str  # low | medium


@dataclass(frozen=True)
class CleanupResult:
    candidate_id: str
    deleted_files: int
    freed_bytes: int
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class HealthCheckItem:
    check_id: str
    status: str  # ok | warning | error | info
    summary: str
    detail: str = ""
    usage_percent: float | None = None
    free_bytes: int | None = None
