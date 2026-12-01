"""Coordinate safe acquisition, normalization and explicit self-test operations."""

from dataclasses import fields
from datetime import datetime, timezone
from threading import Lock

from studio.core.commands import run_command
from .discovery import discover
from .models import HealthSnapshot, HealthStatus, PhysicalDevice
from .nvme import identify_nvme, read_nvme
from .permissions import device_number
from .self_tests import TestResult, UDisksDrive
from .smartctl import read, unavailable

_SNAPSHOT_FIELDS = {field.name for field in fields(HealthSnapshot)}
_MEASURED = {"healthy", "attention", "critical"}


class StorageHealthService:
    def __init__(self, runner=run_command):
        self.runner = runner
        self._test_lock = Lock()
        self._started_tests = {}

    def devices(self) -> list[PhysicalDevice]:
        return discover(self.runner)

    def inspect(self, device: PhysicalDevice) -> HealthSnapshot:
        return self._inspect(device, UDisksDrive.find(device))

    def inspect_authorized(self, device: PhysicalDevice) -> HealthSnapshot:
        current = next((drive for drive in self.devices() if drive.path == device.path
                        and drive.identity == device.identity and drive.persistent_identity), None)
        target = UDisksDrive.find(current) if current is not None else None
        if target is None:
            result = TestResult(False, "permission_denied")
        else:
            result = target.refresh()
        if result.ok:
            fresh = UDisksDrive.find(current)
            return self._inspect(current, fresh)
        status = HealthStatus.PERMISSION_REQUIRED if result.code == "permission_denied" else HealthStatus.UNKNOWN
        return HealthSnapshot(device.identity, datetime.now(timezone.utc).isoformat(), status, (result.code,))

    def _inspect(self, device, udisks):
        if device_number(device.path) is None:
            data = unavailable("unknown", "device_disconnected")
        elif device.kind == "emmc":
            data = unavailable("unsupported", "unsupported")
        else:
            # Do not wake known or possible rotational disks during a read.
            no_wakeup = device.kind in {"hdd", "ata"}
            drive_type = {"sata": "sat", "sas": "scsi"}.get(device.transport) if no_wakeup else None
            data = read(device.path, self.runner, no_wakeup=no_wakeup, drive_type=drive_type)
            if data["status"] not in _MEASURED and device.kind == "nvme":
                fallback = read_nvme(device.path, self.runner)
                if fallback["status"] in _MEASURED or fallback["status"] == "permission_required":
                    data = fallback
            if data["status"] not in _MEASURED and data.get("code") != "sleeping" and udisks:
                data = udisks.measure() or data

        if udisks:
            if device.kind == "nvme" and not data.get("self_test_options") and data["status"] in _MEASURED:
                data["self_test_options"] = identify_nvme(device.path, self.runner)
            if not device.persistent_identity:
                data["self_test_options"] = {}
            elif udisks.test_status == "running":
                data["self_test_status"] = "running"
                data["self_test_options"] = {"abort": None}
            else:
                data["self_test_status"] = data.get("self_test_status") or udisks.test_status
        else:
            data["self_test_options"] = {}
        if data["status"] == "unsupported" and not data["warnings"]:
            data["warnings"] = ["unsupported"]
        metrics = {key: value for key, value in data.items()
                   if key not in _SNAPSHOT_FIELDS and key not in {"exit_bits", "measured_timestamp"}
                   and type(value) in (int, float)}
        timestamp = data.get("measured_timestamp")
        measured_at = datetime.fromtimestamp(timestamp, timezone.utc) if timestamp else datetime.now(timezone.utc)
        values = {key: value for key, value in data.items() if key in _SNAPSHOT_FIELDS}
        values.update(status=HealthStatus(data["status"]), warnings=tuple(data["warnings"]))
        return HealthSnapshot(device.identity, measured_at.isoformat(), metrics=metrics, **values)

    def self_test(self, device: PhysicalDevice, action: str) -> TestResult:
        if action not in {"short", "extended", "conveyance", "abort"}:
            return TestResult(False, "unsupported")
        with self._test_lock:
            # Re-resolve hardware after the confirmation dialog. A reused /dev path
            # must not let a pending action start a test on a replacement disk.
            if not device.persistent_identity:
                return TestResult(False, "unsupported")
            current = next((disk for disk in self.devices()
                            if disk.path == device.path and disk.identity == device.identity), None)
            if current is None:
                return TestResult(False, "device_disconnected")
            target = UDisksDrive.find(current)
            if target is None:
                return TestResult(False, "unsupported")
            snapshot = self._inspect(current, target)
            if action not in snapshot.self_test_options:
                return TestResult(False, "busy" if snapshot.self_test_status == "running" else "unsupported")
            last_start = self._started_tests.get(target.path)
            if last_start is not None and action != "abort":
                # Cached UDisks properties can briefly lag behind a successful start.
                if (datetime.now(timezone.utc) - last_start).total_seconds() < 30:
                    return TestResult(False, "busy")
            result = target.perform_test(action)
            if result.ok:
                if action == "abort":
                    self._started_tests.pop(target.path, None)
                else:
                    self._started_tests[target.path] = datetime.now(timezone.utc)
            return result
