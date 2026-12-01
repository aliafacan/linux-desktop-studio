"""Power Management & Hibernate readiness module for Zorin Desktop Studio."""

from __future__ import annotations

from studio.power.readiness import (
    KernelResumeInfo,
    MemorySwapInfo,
    NvidiaPowerInfo,
    PowerCapabilities,
    PowerReadinessReport,
    SecureBootInfo,
    collect_power_readiness,
    query_logind_capabilities,
    trigger_power_action,
)

__all__ = [
    "KernelResumeInfo",
    "MemorySwapInfo",
    "NvidiaPowerInfo",
    "PowerCapabilities",
    "PowerReadinessReport",
    "SecureBootInfo",
    "collect_power_readiness",
    "query_logind_capabilities",
    "trigger_power_action",
]
