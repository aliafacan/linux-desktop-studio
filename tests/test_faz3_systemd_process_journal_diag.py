from __future__ import annotations

import json
import os
from pathlib import Path
import pytest

from applications import ApplicationIssue
from studio.startup.diagnostics import collect_diagnostics
from studio.startup.journal_reader import export_journal_text, parse_journal_json_lines
from studio.startup.process_metrics import (
    ProcessSample,
    match_process_confidence,
    measure_cpu_percent,
    read_proc_sample,
)
from studio.startup.systemd_user import (
    SystemdUnitInfo,
    can_mutate_unit,
    is_critical_gnome_unit,
    parse_show_output,
    parse_unit_files_output,
    run_user_unit_action,
)
from studio.startup.xdg_autostart import DuplicateAutostartGroup, XdgAutostartEntry


def test_systemd_unit_safety_rules():
    assert is_critical_gnome_unit("gnome-shell@wayland.service") is True
    assert is_critical_gnome_unit("pipewire.service") is True
    assert is_critical_gnome_unit("my-backup.service") is False

    user_svc = SystemdUnitInfo(
        name="my-backup.service",
        unit_type="service",
        scope="user",
        description="Backup",
        unit_file_state="enabled",
        load_state="loaded",
        active_state="active",
        sub_state="running",
    )
    assert can_mutate_unit(user_svc) == (True, "")

    sys_svc = SystemdUnitInfo(**{**user_svc.__dict__, "scope": "system"})
    assert can_mutate_unit(sys_svc)[0] is False
    with pytest.raises(PermissionError):
        run_user_unit_action(sys_svc, "stop")

    sock = SystemdUnitInfo(**{**user_svc.__dict__, "unit_type": "socket"})
    assert can_mutate_unit(sock)[0] is False

    masked = SystemdUnitInfo(**{**user_svc.__dict__, "unit_file_state": "masked"})
    assert can_mutate_unit(masked)[0] is False

    crit = SystemdUnitInfo(**{**user_svc.__dict__, "name": "gnome-session.service", "is_critical_gnome": True})
    assert can_mutate_unit(crit)[0] is False

    uf = parse_unit_files_output("foo.service enabled\nbar.timer static\n")
    assert uf == {"foo.service": "enabled", "bar.timer": "static"}
    props = parse_show_output("MainPID=1234\nResult=success\n")
    assert props == {"MainPID": "1234", "Result": "success"}


def test_process_metrics_and_pid_reuse_guard():
    pid = os.getpid()
    sample = read_proc_sample(pid)
    assert sample is not None
    assert sample.pid == pid
    assert sample.start_ticks > 0

    # First measurement returns None for CPU% (needs interval)
    pct1, prev_s, prev_t = measure_cpu_percent(pid, None, None)
    assert pct1 is None
    assert prev_s is not None

    # PID reuse guard: mismatched start_ticks returns None
    fake_prev = ProcessSample(
        pid=pid,
        start_ticks=sample.start_ticks + 999,
        cpu_ticks=0,
        rss_kib=100,
        exe_path="",
        cgroup_unit="",
        uptime_seconds=1.0,
    )
    pct_reused, _, _ = measure_cpu_percent(pid, fake_prev, (prev_t or 100) - 10)
    assert pct_reused is None

    assert match_process_confidence(sample, expected_main_pid=pid) == "exact"
    assert match_process_confidence(sample, expected_exe=sample.exe_path) in {"exact", "probable"}
    assert match_process_confidence(None) == "unknown"


def test_journal_parsing_and_redacted_export():
    raw = json.dumps(
        {
            "__REALTIME_TIMESTAMP": "1700000000000000",
            "_SYSTEMD_USER_UNIT": "demo.service",
            "PRIORITY": "3",
            "MESSAGE": "Failed with token=supersecret123",
        }
    )
    recs = parse_journal_json_lines(raw)
    assert len(recs) == 1
    assert recs[0].priority == "err"
    exported = export_journal_text(recs)
    assert "supersecret123" not in exported
    assert "token=[REDACTED]" in exported


def test_diagnostics_aggregation():
    broken = XdgAutostartEntry(
        filename="broken.desktop",
        name="Broken",
        exec_cmd="/nonexistent/bin",
        icon="",
        comment="",
        working_dir="/nonexistent/dir",
        enabled=True,
        hidden=False,
        is_system=False,
        has_user_override=False,
        is_studio_managed=False,
        path=Path("/tmp/broken.desktop"),
        exec_valid=False,
        working_dir_valid=False,
        desktop_compatible=False,
    )
    failed_unit = SystemdUnitInfo(
        name="bad.service",
        unit_type="service",
        scope="user",
        description="",
        unit_file_state="enabled",
        load_state="loaded",
        active_state="failed",
        sub_state="failed",
        result="exit-code",
    )
    items = collect_diagnostics(
        autostart_entries=[broken],
        duplicate_groups=[DuplicateAutostartGroup("identical_exec", "high", (broken,))],
        systemd_units=[failed_unit],
        desktop_issues=[ApplicationIssue("missing_executable", "App", "missing")],
        watcher_lock_busy=True,
    )
    cats = {i.category for i in items}
    assert {
        "missing_executable",
        "invalid_working_dir",
        "incompatible_condition",
        "duplicate_autostart",
        "failed_service",
        "watcher_conflict",
    }.issubset(cats)
