"""Bounded, redacted action history store."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
import os
from pathlib import Path

from studio.core.atomic_io import atomic_write_json
from studio.core.redaction import redact_sensitive_text

DEFAULT_HISTORY_PATH = Path.home() / ".local" / "share" / "zorin-desktop-studio" / "history.json"
MAX_HISTORY_RECORDS = 300


@dataclass(frozen=True)
class HistoryEntry:
    timestamp: str
    category: str
    action: str
    target: str
    status: str
    detail: str = ""


class ActionHistoryStore:
    """Stores startup and service management operations with secret redaction."""

    def __init__(self, path: Path | None = None):
        if path is not None:
            self.path = path
        else:
            xdg_data = os.environ.get("XDG_DATA_HOME")
            base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"
            self.path = base / "zorin-desktop-studio" / "history.json"

    def load(self) -> list[HistoryEntry]:
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return []
        if not isinstance(raw, list):
            return []
        entries: list[HistoryEntry] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            entries.append(
                HistoryEntry(
                    timestamp=str(item.get("timestamp", "")),
                    category=str(item.get("category", "")),
                    action=str(item.get("action", "")),
                    target=str(item.get("target", "")),
                    status=str(item.get("status", "")),
                    detail=str(item.get("detail", "")),
                )
            )
        return entries

    def record(
        self,
        *,
        category: str,
        action: str,
        target: str,
        status: str,
        detail: str = "",
    ) -> HistoryEntry:
        entry = HistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            category=category,
            action=action,
            target=redact_sensitive_text(target),
            status=status,
            detail=redact_sensitive_text(detail),
        )
        entries = self.load()
        entries.insert(0, entry)
        trimmed = entries[:MAX_HISTORY_RECORDS]
        atomic_write_json(self.path, [asdict(item) for item in trimmed], mode=0o600)
        return entry

    def clear(self) -> None:
        atomic_write_json(self.path, [], mode=0o600)
