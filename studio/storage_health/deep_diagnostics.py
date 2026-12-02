"""Read-only deep storage diagnostics and hardware self-test option builder."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .models import HealthSnapshot, HealthStatus, PhysicalDevice
from .service import StorageHealthService


_ERROR_COUNTER_KEYS = (
    "reallocated_sectors",
    "pending_sectors",
    "uncorrectable_errors",
    "media_errors",
    "crc_errors",
    "error_log_entries",
)


@dataclass(frozen=True)
class DeepDiagnosticReport:
    device_identity: str
    device_model: str
    device_path: str
    kind: str
    started_at: str
    finished_at: str
    overall_status: str
    warnings: tuple[str, ...]
    new_error_deltas: dict[str, int]
    attributes: tuple[dict[str, Any], ...]
    self_test_logs: tuple[dict[str, Any], ...]
    error_logs: tuple[str, ...]
    firmware: str
    controller_info: str
    unsupported_checks: tuple[str, ...]
    recommendations: tuple[str, ...]
    critical_backup_warning: bool
    snapshot: HealthSnapshot


def supported_diagnostic_options(
    device: PhysicalDevice | None,
    snapshot: HealthSnapshot | None,
) -> list[dict[str, Any]]:
    """Describe available diagnostic levels for the selected physical drive."""
    if device is None:
        return []
    opts = snapshot.self_test_options if snapshot is not None else {}
    critical = snapshot is not None and snapshot.status == HealthStatus.CRITICAL
    return [
        {
            "id": "deep_report",
            "title_tr": "Ayrıntılı Sağlık Raporu (Salt Okunur)",
            "title_en": "Detailed Health Report (Read-Only)",
            "desc_tr": "Genişletilmiş SMART/NVMe özniteliklerini, hata günlüklerini, öz test geçmişini ve önceki ölçüme göre hata artışlarını toplar.",
            "desc_en": "Collects extended SMART/NVMe attributes, error logs, self-test history, and error counter deltas vs. the previous measurement.",
            "supported": True,
            "duration_min": None,
            "impact_tr": "Çok düşük (salt okunur)",
            "impact_en": "Minimal (read-only)",
            "auth_required": False,
            "backup_warning": False,
        },
        {
            "id": "short",
            "title_tr": "Kısa Donanım Öz Testi",
            "title_en": "Short Hardware Self-Test",
            "desc_tr": "Sürücünün kontrolcü, önbellek ve temel okuma yollarını denetler. Yüzeydeki tüm sektörleri taramaz.",
            "desc_en": "Checks drive controller, cache, and basic read paths. Does not scan the entire disk surface.",
            "supported": "short" in opts and device.persistent_identity,
            "duration_min": opts.get("short"),
            "impact_tr": "Düşük (arka planda çalışır)",
            "impact_en": "Low (runs in background)",
            "auth_required": True,
            "backup_warning": critical,
        },
        {
            "id": "extended",
            "title_tr": "Genişletilmiş Donanım Öz Testi",
            "title_en": "Extended Hardware Self-Test",
            "desc_tr": "Sürücünün kendi donanım rutini ile tüm erişilebilir blokları okuma açısından sınar. Uzun sürebilir.",
            "desc_en": "Runs the drive's full internal read verification across accessible blocks. May take a long time.",
            "supported": "extended" in opts and device.persistent_identity,
            "duration_min": opts.get("extended"),
            "impact_tr": "Orta–Yüksek (G/Ç gecikmesi artabilir)",
            "impact_en": "Medium–High (may increase I/O latency)",
            "auth_required": True,
            "backup_warning": critical,
        },
    ]


def run_deep_diagnostic(
    service: StorageHealthService,
    device: PhysicalDevice,
    previous: HealthSnapshot | None = None,
    *,
    authorized: bool = False,
) -> DeepDiagnosticReport:
    """Collect a comprehensive, strictly read-only storage diagnostic report."""
    started_at = datetime.now(timezone.utc).isoformat()
    snapshot = service.inspect_authorized(device) if authorized else service.inspect(device)
    finished_at = datetime.now(timezone.utc).isoformat()

    deltas: dict[str, int] = {}
    if previous is not None:
        for key in _ERROR_COUNTER_KEYS:
            cur_val = snapshot.metrics.get(key)
            prev_val = previous.metrics.get(key)
            if isinstance(cur_val, (int, float)) and isinstance(prev_val, (int, float)):
                diff = int(cur_val) - int(prev_val)
                if diff != 0:
                    deltas[key] = diff

    raw = snapshot.raw or {}
    raw_attributes = raw.get("attributes") or raw.get("ata_smart_attributes", {}).get("table", [])
    attributes = tuple(item for item in raw_attributes if isinstance(item, dict)) if isinstance(raw_attributes, list) else ()
    self_test_logs = tuple(item for item in snapshot.self_test_log if isinstance(item, dict))
    error_logs: list[str] = []
    if isinstance(raw.get("ata_smart_error_log"), dict):
        summary = raw["ata_smart_error_log"].get("summary", {})
        count = summary.get("count")
        if count:
            error_logs.append(f"ATA SMART error log entries: {count}")
    if isinstance(raw.get("nvme_error_information_log"), list):
        for entry in raw["nvme_error_information_log"][:10]:
            error_logs.append(str(entry))

    unsupported: list[str] = []
    if snapshot.status == HealthStatus.UNSUPPORTED:
        unsupported.append("SMART/NVMe telemetry")
    if not attributes and device.kind != "nvme":
        unsupported.append("Extended ATA SMART attributes")
    if not self_test_logs:
        unsupported.append("Device self-test log")
    if not snapshot.self_test_options:
        unsupported.append("UDisks hardware self-test execution")

    critical = snapshot.status == HealthStatus.CRITICAL or any(
        deltas.get(k, 0) > 0 for k in ("reallocated_sectors", "pending_sectors", "uncorrectable_errors", "media_errors")
    )
    recommendations: list[str] = []
    if critical:
        recommendations.append("Critical health indicators or new error increments detected: back up important data immediately before running intensive tests.")
    elif snapshot.status == HealthStatus.WARNING:
        recommendations.append("Monitor warning attributes closely and verify backups are current.")
    elif snapshot.status == HealthStatus.PERMISSION_REQUIRED:
        recommendations.append("Administrator authorization is required to read full SMART/NVMe telemetry.")
    elif snapshot.status == HealthStatus.HEALTHY:
        recommendations.append("No immediate hardware failure indicators detected.")

    firmware = str(device.firmware or raw.get("firmware_version") or "—")
    controller = f"{device.kind.upper()} · {device.transport or 'unknown'}"

    return DeepDiagnosticReport(
        device_identity=device.identity,
        device_model=device.model or device.name,
        device_path=device.path,
        kind=device.kind,
        started_at=started_at,
        finished_at=finished_at,
        overall_status=snapshot.status.value,
        warnings=snapshot.warnings,
        new_error_deltas=deltas,
        attributes=attributes,
        self_test_logs=self_test_logs,
        error_logs=tuple(error_logs),
        firmware=firmware,
        controller_info=controller,
        unsupported_checks=tuple(unsupported),
        recommendations=tuple(recommendations),
        critical_backup_warning=critical,
        snapshot=snapshot,
    )
