"""Pre-apply rollback snapshot store and reverse-order restoration."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
from typing import Any

from studio.core.atomic_io import atomic_write_json
from studio.profiles.models import RollbackPoint
from studio.profiles.providers.gnome import GSettingsBackend
from studio.profiles.providers.tools import TOOL_SPECS


def default_rollbacks_dir() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "zorin-desktop-studio" / "rollbacks"


class RollbackStore:
    """Stores user-only (0600) rollback snapshots before applying a profile."""

    def __init__(self, rollbacks_dir: Path | None = None):
        self.rollbacks_dir = rollbacks_dir or default_rollbacks_dir()

    def create_snapshot(
        self,
        *,
        profile_id: str,
        profile_name: str,
        backups: dict[str, Any],
    ) -> RollbackPoint:
        self.rollbacks_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.rollbacks_dir, 0o700)
        rid = f"rb-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}"
        snap_path = self.rollbacks_dir / f"{rid}.json"
        payload = {
            "rollback_id": rid,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "profile_id": profile_id,
            "profile_name": profile_name,
            "components": sorted(backups.keys()),
            "backups": backups,
        }
        atomic_write_json(snap_path, payload, mode=0o600)
        return RollbackPoint(
            rollback_id=rid,
            created_at=payload["created_at"],
            profile_id=profile_id,
            profile_name=profile_name,
            snapshot_path=str(snap_path),
            components=tuple(payload["components"]),
        )

    def update_snapshot(self, rollback_id: str, backups: dict[str, Any]) -> None:
        """Persist incremental backup entries into an existing rollback snapshot."""
        snap_path = self.rollbacks_dir / f"{rollback_id}.json"
        if not snap_path.is_file():
            raise FileNotFoundError(f"Rollback snapshot not found: {rollback_id}")
        raw = json.loads(snap_path.read_text(encoding="utf-8"))
        raw["components"] = sorted(backups.keys())
        raw["backups"] = backups
        atomic_write_json(snap_path, raw, mode=0o600)

    def pending_marker_path(self) -> Path:
        return self.rollbacks_dir / ".pending_restore.json"

    def mark_pending_restore(self, rollback_id: str, profile_id: str, profile_name: str) -> Path:
        """Write an atomic marker indicating a profile apply is in progress."""
        self.rollbacks_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.rollbacks_dir, 0o700)
        marker = self.pending_marker_path()
        atomic_write_json(
            marker,
            {
                "rollback_id": rollback_id,
                "profile_id": profile_id,
                "profile_name": profile_name,
                "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            mode=0o600,
        )
        return marker

    def clear_pending_restore(self) -> None:
        self.pending_marker_path().unlink(missing_ok=True)

    def get_pending_restore(self) -> dict[str, Any] | None:
        marker = self.pending_marker_path()
        if not marker.is_file():
            return None
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def list_rollback_points(self) -> list[RollbackPoint]:
        if not self.rollbacks_dir.is_dir():
            return []
        points: list[RollbackPoint] = []
        for path in sorted(self.rollbacks_dir.glob("rb-*.json"), reverse=True):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                points.append(
                    RollbackPoint(
                        rollback_id=str(raw["rollback_id"]),
                        created_at=str(raw.get("created_at", "")),
                        profile_id=str(raw.get("profile_id", "")),
                        profile_name=str(raw.get("profile_name", "")),
                        snapshot_path=str(path),
                        components=tuple(raw.get("components", [])),
                    )
                )
            except Exception:
                continue
        return points

    def restore_rollback_point(
        self,
        rollback_id: str,
        *,
        gsettings_backend: GSettingsBackend | None = None,
    ) -> tuple[list[str], list[str]]:
        """Attempt reverse-order rollback; returns (rolled_back, non_rollbackable)."""
        snap_path = self.rollbacks_dir / f"{rollback_id}.json"
        if not snap_path.is_file():
            raise FileNotFoundError(f"Rollback snapshot not found: {rollback_id}")
        raw = json.loads(snap_path.read_text(encoding="utf-8"))
        backups = raw.get("backups", {})
        gs = gsettings_backend or GSettingsBackend()
        rolled_back: list[str] = []
        non_rollbackable: list[str] = []

        for comp in reversed(list(backups.keys())):
            data = backups[comp]
            if comp in {"gnome/appearance.json", "gnome/windows.json"}:
                for entry in reversed(data.get("entries", [])):
                    item_id = f"{entry['schema']}.{entry['key']}"
                    try:
                        gs.write_key(entry["schema"], entry["key"], entry["type"], entry["value"])
                        rolled_back.append(item_id)
                    except Exception:
                        non_rollbackable.append(item_id)
            elif comp == "gnome/shortcuts.json":
                for entry in reversed(data.get("bindings", [])):
                    item_id = f"{entry['schema']}.{entry['key']}"
                    try:
                        gs.write_key(entry["schema"], entry["key"], entry["type"], entry["value"])
                        rolled_back.append(item_id)
                    except Exception:
                        non_rollbackable.append(item_id)
            elif comp == "extensions/settings.json":
                from studio.extensions.manager import disable_extension, enable_extension

                for uuid, was_enabled in (data.get("states") or {}).items():
                    item_id = f"ext:{uuid}"
                    ok, _ = enable_extension(uuid) if was_enabled else disable_extension(uuid)
                    if ok:
                        rolled_back.append(item_id)
                    else:
                        non_rollbackable.append(item_id)
            elif comp in TOOL_SPECS:
                spec = TOOL_SPECS[comp]
                path: Path = spec["path_fn"]()
                if data.get("had_file") and isinstance(data.get("previous"), dict):
                    try:
                        atomic_write_json(path, data["previous"], mode=0o600)
                        rolled_back.append(comp)
                    except Exception:
                        non_rollbackable.append(comp)
                else:
                    non_rollbackable.append(comp)
            else:
                non_rollbackable.append(comp)

        return rolled_back, non_rollbackable
