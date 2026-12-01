"""Bounded local storage for privacy-safe measurement samples."""

from contextlib import contextmanager
import fcntl
import json
import os

from studio.core.atomic_io import atomic_write_json
from .models import HealthSnapshot, HealthStatus


class HealthHistory:
    def __init__(self, path):
        self.path = path

    def load(self, identity=None):
        try:
            if self.path.is_symlink():
                return []
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [row for row in data if isinstance(row, dict) and (identity is None or row.get("identity") == identity)]

    @contextmanager
    def _locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def append(self, snapshot: HealthSnapshot, limit: int = 1000):
        if snapshot.status not in {HealthStatus.HEALTHY, HealthStatus.ATTENTION, HealthStatus.CRITICAL}:
            return
        sample = snapshot.to_dict()
        for key in ("raw", "self_test_log", "self_test_options"):
            sample.pop(key)
        with self._locked():
            rows = self.load()
            if any(row.get("identity") == snapshot.identity and row.get("measured_at") == snapshot.measured_at
                   for row in rows):
                return
            rows.append(sample)
            atomic_write_json(self.path, rows[-max(1, limit):])

    def delete(self, identity=None):
        with self._locked():
            rows = [] if identity is None else [row for row in self.load() if row.get("identity") != identity]
            atomic_write_json(self.path, rows)
