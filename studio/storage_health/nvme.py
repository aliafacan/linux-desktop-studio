"""Normalize nvme-cli JSON and NVMe specification units."""

import json
import os

NVME_UNIT_BYTES = 512_000


def data_units_to_bytes(value):
    from .smartctl import integer
    units = integer(value)
    return units * NVME_UNIT_BYTES if units is not None else None


def parse_nvme(payload):
    from .smartctl import integer, parse_smartctl
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return parse_smartctl(None)
    if isinstance(payload, dict) and "critical_warning" in payload:
        # nvme-cli JSON emits absolute temperatures. smartctl JSON uses Celsius.
        nvme = payload.copy()
        kelvin = integer(nvme.get("temperature"))
        nvme["temperature"] = kelvin - 273 if kelvin else None
        nvme["temperature_sensors"] = [
            kelvin - 273 if (kelvin := integer(payload.get(f"temperature_sensor_{index}"))) else None
            for index in range(1, 9)
        ]
        payload = {"nvme_smart_health_information_log": nvme}
    return parse_smartctl(payload)


def read_nvme(path, runner):
    from .smartctl import unavailable
    result = runner(["nvme", "smart-log", path, "-o", "json"], timeout=8,
                    env={**os.environ, "LC_ALL": "C"}, redact_output=False)
    if result.ok:
        return parse_nvme(result.stdout)
    if result.timed_out:
        return unavailable("unknown", "timeout")
    if result.missing_binary:
        return unavailable("unsupported", "missing_tool")
    if any(message in result.stderr.lower() for message in ("permission denied", "operation not permitted")):
        return unavailable("permission_required", "permission_denied")
    return unavailable("unsupported", "unsupported")


def identify_nvme(path, runner):
    from .smartctl import integer
    response = runner(["nvme", "id-ctrl", path, "-o", "json"], timeout=5, redact_output=False)
    if not response.ok:
        return {}
    try:
        data = json.loads(response.stdout)
    except ValueError:
        return {}
    if not isinstance(data, dict) or not (integer(data.get("oacs")) or 0) & 16:
        return {}
    extended = integer(data.get("edstt"))
    return {"short": None, "extended": extended or None}
