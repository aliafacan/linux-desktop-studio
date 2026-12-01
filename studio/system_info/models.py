"""Data models for System & Hardware Information."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class GeneralSystemInfo:
    distro: str
    distro_version: str
    kernel: str
    arch: str
    hostname: str
    desktop_env: str
    gnome_shell_version: str | None
    session_type: str
    uptime_seconds: float
    python_version: str
    gtk_version: str | None = None


@dataclass(frozen=True)
class CpuInfo:
    model: str
    physical_cores: int
    logical_cores: int
    freq_mhz: float | None = None
    temperature_c: float | None = None
    load_1m: float | None = None


@dataclass(frozen=True)
class MemoryInfo:
    total_bytes: int
    available_bytes: int
    used_bytes: int
    cached_bytes: int
    swap_total_bytes: int
    swap_used_bytes: int
    zram_devices: tuple[str, ...] = ()


@dataclass(frozen=True)
class GpuInfo:
    name: str
    vendor: str
    driver: str = ""
    driver_version: str = ""
    vram_mb: int | None = None
    temperature_c: float | None = None
    utilization_pct: float | None = None
    discrete: bool = False


@dataclass(frozen=True)
class StorageMountInfo:
    device: str
    mount_point: str
    fstype: str
    total_bytes: int
    used_bytes: int
    free_bytes: int


@dataclass(frozen=True)
class BatteryInfo:
    present: bool
    percentage: float | None = None
    status: str = "Unknown"
    health_pct: float | None = None
    energy_full_design_wh: float | None = None
    energy_full_wh: float | None = None
    ac_online: bool | None = None
    power_profile: str | None = None


@dataclass(frozen=True)
class SystemSnapshot:
    general: GeneralSystemInfo
    cpu: CpuInfo
    memory: MemoryInfo
    gpus: tuple[GpuInfo, ...]
    storage: tuple[StorageMountInfo, ...]
    battery: BatteryInfo

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
