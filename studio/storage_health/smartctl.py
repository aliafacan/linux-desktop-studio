"""Parse smartmontools JSON without discarding usable nonzero exit statuses."""

from __future__ import annotations

import json
import os

from studio.core.commands import run_command
from .nvme import data_units_to_bytes

NVME_WARNINGS = (
    "nvme_spare", "nvme_temperature", "nvme_reliability", "nvme_read_only",
    "nvme_volatile_backup", "nvme_persistent_region",
)

ATA_METRICS = {
    "pending_sectors": "current-pending-sector",
    "reallocated_sectors": "reallocated-sector-ct",
    "offline_uncorrectable": "offline-uncorrectable",
    "reported_uncorrectable": "reported-uncorrect",
    "crc_errors": "udma-crc-error-count",
    "power_cycles": "power-cycle-count",
}

NVME_METRICS = {
    "available_spare": ("available_spare", "avail_spare"),
    "available_spare_threshold": ("available_spare_threshold", "spare_thresh"),
    "percentage_used": ("percentage_used", "percent_used"),
    "media_errors": ("media_errors",),
    "unsafe_shutdowns": ("unsafe_shutdowns",),
    "power_on_hours": ("power_on_hours",),
    "power_cycles": ("power_cycles",),
    "host_read_commands": ("host_reads", "host_read_commands"),
    "host_write_commands": ("host_writes", "host_write_commands"),
    "controller_busy_time": ("controller_busy_time", "ctrl_busy_time"),
    "error_log_entries": ("num_err_log_entries",),
    "warning_temperature_time": ("warning_temp_time",),
    "critical_temperature_time": ("critical_comp_time", "critical_temp_time"),
    "thermal_transition_1": ("thermal_mgmt_t1_trans_count", "thm_temp1_trans_count"),
    "thermal_transition_2": ("thermal_mgmt_t2_trans_count", "thm_temp2_trans_count"),
    "thermal_time_1": ("thermal_mgmt_t1_total_time", "thm_temp1_total_time"),
    "thermal_time_2": ("thermal_mgmt_t2_total_time", "thm_temp2_total_time"),
}


def mapping(value):
    return value if isinstance(value, dict) else {}


def integer(value):
    if type(value) is int:
        return value if value >= 0 else None
    if isinstance(value, str):
        try:
            number = int(value.strip().replace(",", ""), 16 if value.lower().startswith("0x") else 10)
            return number if number >= 0 else None
        except ValueError:
            pass
    return None


def unavailable(status, code):
    return {"status": status, "code": code, "warnings": [code]}


def _attributes(data):
    table = mapping(data.get("ata_smart_attributes")).get("table")
    if not isinstance(table, list):
        return {}
    return {
        str(row.get("name", "")).lower().replace("_", "-"): integer(mapping(row.get("raw")).get("value"))
        for row in table if isinstance(row, dict)
    }


def _self_tests(data):
    ata = mapping(data.get("ata_smart_data"))
    capabilities = mapping(ata.get("capabilities"))
    status = mapping(ata.get("self_test")).get("status")
    status = mapping(status)
    durations = mapping(mapping(ata.get("self_test")).get("polling_minutes"))
    options = {}
    if capabilities.get("self_tests_supported") is True or durations:
        options = {"short": integer(durations.get("short")), "extended": integer(durations.get("extended"))}
        if capabilities.get("conveyance_self_test_supported") is True or "conveyance" in durations:
            options["conveyance"] = integer(durations.get("conveyance"))
    if mapping(data.get("nvme_optional_admin_commands")).get("self_test") is True:
        options = {"short": None, "extended": None}
    log = mapping(data.get("ata_smart_self_test_log"))
    table = mapping(log.get("extended") or log.get("standard")).get("table", [])
    nvme = mapping(data.get("nvme_self_test_log"))
    if nvme:
        table = nvme.get("table", [])
    remaining = integer(status.get("remaining_percent"))
    current = None
    progress = None
    status_value = integer(status.get("value"))
    if remaining is not None and remaining <= 100 and status_value is not None and status_value >> 4 == 15:
        current, progress = "running", 100 - remaining
    operation = integer(mapping(nvme.get("current_self_test_operation")).get("value"))
    if operation:
        current = "running"
        progress = integer(nvme.get("current_self_test_completion_percent"))
    if current is None and isinstance(table, list) and table:
        result = mapping(mapping(table[0]).get("self_test_result") or mapping(table[0]).get("status"))
        value = integer(result.get("value"))
        if value is not None:
            value = value if nvme else value >> 4
            if value != 15:
                current = "success" if value == 0 else "aborted" if value < 3 else "failed"
    if current is None and options:
        current = "idle"
    if current == "running":
        options = {"abort": None}
    return options, current, progress, table if isinstance(table, list) else []


def parse_smartctl(payload, returncode=0):
    try:
        data = json.loads(payload) if isinstance(payload, str) else payload
    except (TypeError, ValueError):
        data = None
    if not isinstance(data, dict):
        return unavailable("unknown", "invalid_json")

    overall = mapping(data.get("smart_status")).get("passed")
    nvme = mapping(data.get("nvme_smart_health_information_log"))
    bits = integer(nvme.get("critical_warning"))
    attrs = _attributes(data)
    metrics = {key: attrs.get(name) for key, name in ATA_METRICS.items()}
    for key, aliases in NVME_METRICS.items():
        metrics[key] = next((value for alias in aliases if (value := integer(nvme.get(alias))) is not None), metrics.get(key))
    temperature = nvme.get("temperature", mapping(data.get("temperature")).get("current"))
    metrics["temperature_c"] = temperature if type(temperature) in (int, float) else None
    power_on = mapping(data.get("power_on_time"))
    if metrics["power_on_hours"] is None:
        metrics["power_on_hours"] = integer(power_on.get("hours"))
    if metrics["power_cycles"] is None:
        metrics["power_cycles"] = integer(data.get("power_cycle_count"))
    metrics["data_read_bytes"] = data_units_to_bytes(nvme.get("data_units_read"))
    metrics["data_written_bytes"] = data_units_to_bytes(nvme.get("data_units_written"))
    for index in range(1, 9):
        sensors = nvme.get("temperature_sensors")
        if isinstance(sensors, list) and index <= len(sensors) and type(sensors[index - 1]) in (int, float):
            metrics[f"temperature_sensor_{index}"] = sensors[index - 1]

    warnings = []
    critical = overall is False or bool(returncode & 8) or bool(bits)
    if overall is False or returncode & 8:
        warnings.append("smart_failed")
    if bits:
        warnings.append("nvme_critical_warning")
        warnings.extend(label for bit, label in enumerate(NVME_WARNINGS) if bits & (1 << bit))
        if bits & ~63:
            warnings.append("nvme_reserved_warning")
    spare, threshold = metrics["available_spare"], metrics["available_spare_threshold"]
    if spare is not None and threshold is not None and spare < threshold and "nvme_spare" not in warnings:
        warnings.append("nvme_spare")
    for key in ("pending_sectors", "reallocated_sectors", "offline_uncorrectable", "media_errors"):
        if metrics[key]:
            warnings.append(key)
    if (metrics["percentage_used"] or 0) >= 100:
        warnings.append("endurance_used")
    if returncode & 16:
        warnings.append("smart_threshold")
    options, test_status, progress, test_log = _self_tests(data)
    if test_status == "failed" or returncode & 128:
        warnings.append("self_test_failed")
    status = (
        "critical" if critical else "attention" if warnings else "healthy" if overall is True or bits == 0
        else "unsupported" if mapping(data.get("smart_support")).get("available") is False else "unknown"
    )
    return {
        **metrics, "status": status, "warnings": warnings, "exit_bits": returncode, "raw": data,
        "self_test_options": options, "self_test_status": test_status, "self_test_progress": progress,
        "self_test_log": test_log,
    }


def read(path, runner=run_command, *, no_wakeup=False, drive_type=None):
    args = ["smartctl", "-x", "-j"]
    if drive_type:
        args += ["-d", drive_type]
    if no_wakeup:
        args += ["-n", "standby,3,5" if drive_type == "sat" else "standby,3"]
    result = runner(args + [path], timeout=15, env={**os.environ, "LC_ALL": "C"}, redact_output=False)
    if result.missing_binary:
        return unavailable("unsupported", "missing_tool")
    if result.timed_out:
        return unavailable("unknown", "timeout")
    parsed = parse_smartctl(result.stdout, result.returncode if result.returncode >= 0 else 0)
    combined = (result.stderr + " " + result.stdout).casefold()
    if any(message in combined for message in ("permission denied", "operation not permitted", "access denied")):
        return unavailable("permission_required", "permission_denied")
    if no_wakeup and result.returncode == 3 and any(state in combined for state in ("standby", "sleep mode")):
        return unavailable("unknown", "sleeping")
    if no_wakeup and drive_type == "sat" and result.returncode == 5 and "power mode" in combined:
        return unavailable("unknown", "power_mode_unavailable")
    if result.returncode & 3 and parsed["status"] == "unknown" and parsed.get("raw"):
        return unavailable("unsupported", "unsupported")
    return parsed
