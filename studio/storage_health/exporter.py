"""Local exports exclude identifiers and mount locations by default."""

from dataclasses import asdict
import csv
import io
import json
import re

_PRIVATE = (
    "serial", "wwn", "eui", "nguid", "uuid", "guid", "mountpoint", "subsystemnqn",
    "logicalunitid", "logicalunitidentifier", "path", "hostname",
)


def _safe(value, secrets, *, include_serial=False):
    if isinstance(value, dict):
        clean = {}
        for key, item in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", key.lower())
            if any(marker in normalized for marker in _PRIVATE):
                if include_serial and "serial" in normalized:
                    clean[key] = item
            elif normalized != "argv":
                clean[key] = _safe(item, secrets, include_serial=include_serial)
        return clean
    if isinstance(value, (list, tuple)):
        return [_safe(item, secrets, include_serial=include_serial) for item in value]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[MASKED]")
        return re.sub(r"/(?:dev|home|media|mnt|run/user)/[^\s,;]+", "[MASKED]", value)
    return value


def _cell(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def export(device, snapshot, fmt="json", *, include_serial=False, history=(), include_raw=False):
    device_data = asdict(device)
    snap = snapshot.to_dict()
    secrets = () if include_serial else (device.serial, snapshot.raw.get("serial_number"))
    if not include_raw:
        snap.pop("raw", None)
    data = _safe({"device": device_data, "snapshot": snap, "history": list(history)}, secrets,
                 include_serial=include_serial)
    if device.serial and not include_serial:
        data["device"]["serial"] = "[MASKED]"
    fmt = fmt.lower()
    if fmt == "json":
        return json.dumps(data, indent=2, ensure_ascii=False)
    flat = {f"{group}_{key}": _cell(value) for group in ("device", "snapshot")
            for key, value in data[group].items()}
    if data["history"]:
        flat["history"] = _cell(data["history"])
    if fmt == "csv":
        def spreadsheet_safe(value):
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + value
            return value

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=flat)
        writer.writeheader()
        writer.writerow({key: spreadsheet_safe(value) for key, value in flat.items()})
        return output.getvalue()
    if fmt in {"txt", "text", "markdown", "md"}:
        markdown = fmt in {"markdown", "md"}
        return "\n".join(f"- **{key}** · {value}" if markdown else f"{key} · {value}"
                         for key, value in flat.items()) + "\n"
    raise ValueError("unsupported format")
