"""Read-only journalctl user log reader with redacted export."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import shutil
import subprocess

from studio.core.redaction import redact_sensitive_text


@dataclass(frozen=True)
class JournalRecord:
    timestamp: str
    unit: str
    priority: str
    message: str


_PRIORITY_NAMES = {
    "0": "emerg",
    "1": "alert",
    "2": "crit",
    "3": "err",
    "4": "warning",
    "5": "notice",
    "6": "info",
    "7": "debug",
}


def parse_journal_json_lines(stdout: str, *, search: str = "") -> list[JournalRecord]:
    records: list[JournalRecord] = []
    needle = search.strip().casefold()
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        msg = str(obj.get("MESSAGE", ""))
        unit = str(obj.get("_SYSTEMD_USER_UNIT") or obj.get("_SYSTEMD_UNIT") or obj.get("SYSLOG_IDENTIFIER") or "")
        prio = _PRIORITY_NAMES.get(str(obj.get("PRIORITY", "6")), "info")
        ts_us = obj.get("__REALTIME_TIMESTAMP")
        ts_str = ""
        if ts_us:
            try:
                ts_str = datetime.fromtimestamp(int(ts_us) / 1_000_000).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OSError):
                ts_str = ""
        if needle and needle not in f"{unit} {msg}".casefold():
            continue
        records.append(JournalRecord(timestamp=ts_str, unit=unit, priority=prio, message=msg))
    return records


def query_user_journal(
    *,
    unit: str = "",
    boot_offset: int = 0,
    priority: str = "",
    limit: int = 200,
    search: str = "",
) -> list[JournalRecord]:
    """Query user journalctl logs safely (read-only)."""
    if not shutil.which("journalctl"):
        return []
    cmd = ["journalctl", "--user", "--no-pager", "-o", "json", "-n", str(max(1, min(limit, 1000)))]
    if boot_offset <= 0:
        cmd.extend(["-b", str(boot_offset)])
    if unit:
        cmd.extend(["-u", unit])
    if priority:
        cmd.extend(["-p", priority])

    res = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
    if res.returncode != 0:
        return []
    return parse_journal_json_lines(res.stdout, search=search)


def export_journal_text(records: list[JournalRecord]) -> str:
    """Format journal records with sensitive text redaction."""
    lines = [
        f"[{r.timestamp}] [{r.priority.upper()}] {r.unit}: {redact_sensitive_text(r.message)}"
        for r in records
    ]
    return "\n".join(lines) + ("\n" if lines else "")
