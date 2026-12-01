"""Staged profile restore with exclusive apply lock, watcher coordination, and rollback."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
from typing import Any

from studio.core.history import ActionHistoryStore
from studio.desktop.watcher_lock import WatcherPauseController
from studio.profiles.compatibility import check_profile_compatibility
from studio.profiles.models import ProfileBundle, RestoreReport
from studio.profiles.providers.extensions import apply_extensions
from studio.profiles.providers.gnome import GSettingsBackend, apply_gnome_entries
from studio.profiles.providers.layouts import apply_layouts
from studio.profiles.providers.services import apply_user_services
from studio.profiles.providers.shortcuts import apply_shortcuts
from studio.profiles.providers.startup import apply_startup_preferences
from studio.profiles.providers.tools import apply_tool_settings
from studio.profiles.rollback import RollbackStore


class ConcurrentApplyError(RuntimeError):
    """Raised when another profile apply operation is already running."""


class _ProfileApplyLock:
    def __init__(self, lock_path: Path | None = None):
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        self.lock_path = lock_path or (runtime / f"zorin-desktop-studio-profile-apply-{os.getuid()}.lock")
        self._fd: int | None = None

    def acquire(self) -> bool:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(self._fd)
        except OSError:
            pass
        self._fd = None


class ProfileRestoreService:
    """Applies selected profile items safely with rollback and watcher coordination."""

    def __init__(
        self,
        *,
        rollback_store: RollbackStore | None = None,
        history_store: ActionHistoryStore | None = None,
        pause_controller: WatcherPauseController | None = None,
        gsettings_backend: GSettingsBackend | None = None,
        apply_lock_path: Path | None = None,
    ):
        self.rollback_store = rollback_store or RollbackStore()
        self.history_store = history_store or ActionHistoryStore()
        self.pause_controller = pause_controller or WatcherPauseController()
        self.gsettings_backend = gsettings_backend or GSettingsBackend()
        self._apply_lock = _ProfileApplyLock(apply_lock_path)

    def apply_profile(
        self,
        bundle: ProfileBundle,
        selected_ids: set[str],
        *,
        layout_conflict_mode: str = "rename",
        rollback_on_error: bool = True,
    ) -> RestoreReport:
        if not self._apply_lock.acquire():
            raise ConcurrentApplyError("Another profile apply operation is already in progress.")

        compat = check_profile_compatibility(bundle)
        if not compat.compatible:
            self._apply_lock.release()
            return RestoreReport(failed=("schema",), warnings=compat.warnings)

        succeeded: list[str] = []
        failed: list[str] = []
        skipped: list[str] = []
        backups: dict[str, Any] = {}
        non_rollbackable: list[str] = []
        rolled_back: list[str] = []

        # Persist pre-apply rollback snapshot and crash-recovery marker BEFORE mutating host state.
        rb_point = self.rollback_store.create_snapshot(
            profile_id=bundle.manifest.profile_id,
            profile_name=bundle.manifest.name,
            backups=backups,
        )
        self.rollback_store.mark_pending_restore(
            rb_point.rollback_id, bundle.manifest.profile_id, bundle.manifest.name
        )
        completed = False

        try:
            self.pause_controller.pause(ttl_seconds=90.0)
            comps = bundle.components

            for comp_name in ("gnome/appearance.json", "gnome/windows.json"):
                if comp_name in comps:
                    s, f, b = apply_gnome_entries(comps[comp_name], selected_ids, self.gsettings_backend)
                    succeeded.extend(s)
                    failed.extend(f)
                    if b.get("entries"):
                        backups[comp_name] = b
                        self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if "gnome/shortcuts.json" in comps:
                self.pause_controller.pause(ttl_seconds=90.0)
                s, f, b = apply_shortcuts(comps["gnome/shortcuts.json"], selected_ids, self.gsettings_backend)
                succeeded.extend(s)
                failed.extend(f)
                if b.get("bindings") or b.get("custom"):
                    backups["gnome/shortcuts.json"] = b
                    self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if "desktop/layouts.json" in comps or "desktop/launchers.json" in comps:
                self.pause_controller.pause(ttl_seconds=90.0)
                s, f, b = apply_layouts(
                    comps.get("desktop/layouts.json", {}),
                    comps.get("desktop/launchers.json", {}),
                    selected_ids,
                    conflict_mode=layout_conflict_mode,
                )
                succeeded.extend(s)
                failed.extend(f)
                if s:
                    non_rollbackable.extend(s)
                    backups["desktop/layouts.json"] = b
                    self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if "startup/xdg.json" in comps:
                s, f, b = apply_startup_preferences(comps["startup/xdg.json"], selected_ids)
                succeeded.extend(s)
                failed.extend(f)
                if b.get("entries"):
                    backups["startup/xdg.json"] = b
                    self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if "startup/user-services.json" in comps:
                s, f, b = apply_user_services(comps["startup/user-services.json"], selected_ids)
                succeeded.extend(s)
                failed.extend(f)
                if b.get("units"):
                    backups["startup/user-services.json"] = b
                    self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            for tool_comp in ("tools/desktop-studio.json", "tools/sourcedock.json", "tools/zclone.json"):
                if tool_comp in comps:
                    s, f, b = apply_tool_settings(tool_comp, comps[tool_comp], selected_ids)
                    succeeded.extend(s)
                    failed.extend(f)
                    if s:
                        backups[tool_comp] = b
                        self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if "applications/inventory.json" in comps:
                app_selected = [sid for sid in selected_ids if sid.startswith("app:")]
                skipped.extend(app_selected)

            if "extensions/inventory.json" in comps or "extensions/settings.json" in comps:
                s, f, sk, b = apply_extensions(
                    comps.get("extensions/inventory.json", {}),
                    comps.get("extensions/settings.json", {}),
                    selected_ids,
                )
                succeeded.extend(s)
                failed.extend(f)
                skipped.extend(sk)
                if b.get("states"):
                    backups["extensions/settings.json"] = b
                    self.rollback_store.update_snapshot(rb_point.rollback_id, backups)

            if failed and rollback_on_error:
                rb_ok, rb_non = self.rollback_store.restore_rollback_point(
                    rb_point.rollback_id, gsettings_backend=self.gsettings_backend
                )
                rolled_back.extend(rb_ok)
                non_rollbackable.extend(rb_non)

            self.history_store.record(
                category="profile",
                action="apply",
                target=bundle.manifest.name,
                status="partial" if failed else "success",
                detail=f"ok={len(succeeded)}, failed={len(failed)}, rolled_back={len(rolled_back)}",
            )
            completed = True
            return RestoreReport(
                succeeded=tuple(succeeded),
                failed=tuple(failed),
                skipped=tuple(skipped),
                rolled_back=tuple(rolled_back),
                non_rollbackable=tuple(dict.fromkeys(non_rollbackable)),
                rollback_id=rb_point.rollback_id,
                warnings=compat.warnings,
            )
        finally:
            if completed:
                self.rollback_store.clear_pending_restore()
            self.pause_controller.resume()
            self._apply_lock.release()

    def detect_incomplete_restore(self) -> dict[str, Any] | None:
        """Return metadata for an interrupted profile apply if a crash marker exists."""
        return self.rollback_store.get_pending_restore()

    def recover_incomplete_restore(self) -> tuple[list[str], list[str]] | None:
        """Rollback an interrupted profile apply and clear its pending marker."""
        pending = self.detect_incomplete_restore()
        if not pending:
            return None
        rid = str(pending.get("rollback_id", ""))
        if not rid:
            self.rollback_store.clear_pending_restore()
            return None
        rb_ok, rb_non = self.rollback_store.restore_rollback_point(
            rid, gsettings_backend=self.gsettings_backend
        )
        self.rollback_store.clear_pending_restore()
        return rb_ok, rb_non
