from __future__ import annotations
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    ATTENTION = "attention"
    CRITICAL = "critical"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    PERMISSION_REQUIRED = "permission_required"

@dataclass(frozen=True)
class StorageVolume:
    path: str
    kind: str
    filesystem: str
    mountpoints: tuple[str, ...]
    size_bytes: int | None
    used_bytes: int | None
    free_bytes: int | None


@dataclass(frozen=True)
class PhysicalDevice:
    identity: str
    path: str
    name: str = ""
    model: str = ""
    vendor: str = ""
    serial: str | None = None
    size_bytes: int = 0
    kind: str = "unknown"
    transport: str = ""
    firmware: str = ""
    removable: bool = False
    partitions: tuple[str, ...] = ()
    mountpoints: tuple[str, ...] = ()
    filesystems: tuple[str, ...] = ()
    system_disk: bool = False
    volumes: tuple[StorageVolume, ...] = ()
    persistent_identity: bool = True

@dataclass(frozen=True)
class HealthSnapshot:
    identity: str
    measured_at: str
    status: HealthStatus = HealthStatus.UNKNOWN
    warnings: tuple[str, ...] = ()
    temperature_c: float | None = None
    percentage_used: float | None = None
    available_spare: float | None = None
    data_read_bytes: int | None = None
    data_written_bytes: int | None = None
    media_errors: int | None = None
    unsafe_shutdowns: int | None = None
    power_on_hours: int | None = None
    pending_sectors: int | None = None
    reallocated_sectors: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)
    self_test_options: dict[str, int | None] = field(default_factory=dict)
    self_test_status: str | None = None
    self_test_progress: int | None = None
    self_test_log: list[dict] = field(default_factory=list)
    metrics: dict[str, int | float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d
