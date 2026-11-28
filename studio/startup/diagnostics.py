"""Unified non-destructive diagnostics aggregator (Faz 3)."""

from __future__ import annotations

from dataclasses import dataclass

from applications import ApplicationIssue
from studio.startup.systemd_user import SystemdUnitInfo
from studio.startup.xdg_autostart import DuplicateAutostartGroup, XdgAutostartEntry


@dataclass(frozen=True)
class DiagnosticItem:
    category: str
    source: str
    title: str
    detail: str
    confidence: str  # "high" | "medium" | "low"
    suggested_fix: str


def collect_diagnostics(
    *,
    autostart_entries: list[XdgAutostartEntry] | None = None,
    duplicate_groups: list[DuplicateAutostartGroup] | None = None,
    systemd_units: list[SystemdUnitInfo] | None = None,
    desktop_issues: list[ApplicationIssue] | None = None,
    watcher_lock_busy: bool = False,
) -> list[DiagnosticItem]:
    """Aggregate startup, service, desktop, and watcher diagnostics without mutating anything."""
    items: list[DiagnosticItem] = []

    for entry in autostart_entries or []:
        if entry.broken_symlink:
            items.append(
                DiagnosticItem(
                    category="broken_symlink",
                    source=str(entry.path),
                    title=entry.filename,
                    detail="Broken symbolic link in autostart directory.",
                    confidence="high",
                    suggested_fix="Remove the broken symlink or restore its target.",
                )
            )
            continue
        if not entry.exec_valid:
            items.append(
                DiagnosticItem(
                    category="missing_executable",
                    source=str(entry.path),
                    title=entry.name,
                    detail=f"Executable not found: {entry.exec_cmd}",
                    confidence="high",
                    suggested_fix="Edit the Exec command or disable/remove the entry.",
                )
            )
        if not entry.working_dir_valid:
            items.append(
                DiagnosticItem(
                    category="invalid_working_dir",
                    source=str(entry.path),
                    title=entry.name,
                    detail=f"Invalid Path working directory: {entry.working_dir}",
                    confidence="high",
                    suggested_fix="Update or clear the Path field.",
                )
            )
        if not entry.desktop_compatible:
            items.append(
                DiagnosticItem(
                    category="incompatible_condition",
                    source=str(entry.path),
                    title=entry.name,
                    detail="OnlyShowIn / NotShowIn / TryExec condition does not match current desktop.",
                    confidence="medium",
                    suggested_fix="Review OnlyShowIn/NotShowIn or disable if unneeded.",
                )
            )

    for dup in duplicate_groups or []:
        names = ", ".join(e.filename for e in dup.entries)
        items.append(
            DiagnosticItem(
                category="duplicate_autostart",
                source=names,
                title=dup.entries[0].name if dup.entries else "Duplicate",
                detail=f"Probable duplicate autostart entries ({dup.reason}).",
                confidence=dup.confidence,
                suggested_fix="Disable one of the duplicate entries.",
            )
        )

    for unit in systemd_units or []:
        if unit.active_state == "failed":
            items.append(
                DiagnosticItem(
                    category="failed_service",
                    source=unit.name,
                    title=unit.name,
                    detail=f"Service failed (result={unit.result or 'failed'}, scope={unit.scope}).",
                    confidence="high",
                    suggested_fix="Inspect journal logs before restarting or disabling.",
                )
            )

    for issue in desktop_issues or []:
        items.append(
            DiagnosticItem(
                category=issue.kind,
                source=issue.path or issue.title,
                title=issue.title,
                detail=issue.detail,
                confidence="high",
                suggested_fix="Verify the desktop file or reinstall the application via SourceDock.",
            )
        )

    if watcher_lock_busy:
        items.append(
            DiagnosticItem(
                category="watcher_conflict",
                source="DesktopWatcher",
                title="Watcher Lock Active",
                detail="Another DesktopWatcher instance currently holds the single-instance lock.",
                confidence="high",
                suggested_fix="Stop duplicate watcher processes if unintended.",
            )
        )

    return items
