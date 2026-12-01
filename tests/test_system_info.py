"""Unit tests for System & Hardware Information collector and exporter."""

from __future__ import annotations

import json
from pathlib import Path

from studio.system_info.collector import (
    collect_battery_info,
    collect_gpu_info,
    collect_system_snapshot,
    parse_meminfo,
)
from studio.system_info.exporter import anonymize_text, export_system_report


def test_parse_meminfo_extracts_ram_and_swap() -> None:
    sample = (
        "MemTotal:       16384000 kB\n"
        "MemFree:         2000000 kB\n"
        "MemAvailable:    8192000 kB\n"
        "Cached:          4096000 kB\n"
        "SwapTotal:       4194304 kB\n"
        "SwapFree:        3145728 kB\n"
    )
    mem = parse_meminfo(sample)
    assert mem.total_bytes == 16384000 * 1024
    assert mem.available_bytes == 8192000 * 1024
    assert mem.used_bytes == (16384000 - 8192000) * 1024
    assert mem.swap_total_bytes == 4194304 * 1024
    assert mem.swap_used_bytes == (4194304 - 3145728) * 1024


def test_collect_gpu_info_handles_missing_nvidia_smi(monkeypatch) -> None:
    monkeypatch.setattr("studio.system_info.collector.which_binary", lambda _name: None)
    gpus = collect_gpu_info()
    assert gpus == ()


def test_collect_battery_info_reads_sysfs_mock(tmp_path: Path, monkeypatch) -> None:
    bat = tmp_path / "BAT0"
    bat.mkdir()
    (bat / "type").write_text("Battery\n", encoding="utf-8")
    (bat / "capacity").write_text("87\n", encoding="utf-8")
    (bat / "status").write_text("Discharging\n", encoding="utf-8")
    (bat / "energy_full_design").write_text("50000000\n", encoding="utf-8")
    (bat / "energy_full").write_text("45000000\n", encoding="utf-8")

    ac = tmp_path / "AC"
    ac.mkdir()
    (ac / "type").write_text("Mains\n", encoding="utf-8")
    (ac / "online").write_text("0\n", encoding="utf-8")

    monkeypatch.setattr("studio.system_info.collector.which_binary", lambda _name: None)
    info = collect_battery_info(tmp_path)
    assert info.present is True
    assert info.percentage == 87.0
    assert info.status == "Discharging"
    assert info.health_pct == 90.0
    assert info.ac_online is False


def test_anonymize_text_and_export_formats() -> None:
    masked = anonymize_text(
        "User alice at /home/alice/work on my-laptop ip 192.168.1.42 mac aa:bb:cc:dd:ee:ff",
        username="alice",
        hostname="my-laptop",
    )
    assert "alice" not in masked
    assert "my-laptop" not in masked
    assert "192.168.1.42" not in masked
    assert "aa:bb:cc:dd:ee:ff" not in masked
    assert "[USER]" in masked
    assert "[HOST]" in masked
    assert "[IP]" in masked
    assert "[MAC]" in masked

    snap = collect_system_snapshot()
    txt = export_system_report(snap, fmt="text", anonymize=True)
    assert "Zorin Desktop Studio" in txt
    md = export_system_report(snap, fmt="markdown", anonymize=True)
    assert "# Zorin Desktop Studio" in md
    js = json.loads(export_system_report(snap, fmt="json", anonymize=True))
    assert js["general"]["hostname"] == "[HOST]"


def test_cpu_utilization_uses_counter_deltas(tmp_path):
    from studio.system_info.presentation import cpu_counters, cpu_utilization

    proc_stat = tmp_path / "stat"
    proc_stat.write_text("cpu  10 0 10 70 10 0 0 0 0 0\n")
    first = cpu_counters(proc_stat)
    proc_stat.write_text("cpu  20 0 20 80 20 0 0 0 0 0\n")
    assert cpu_utilization(first, cpu_counters(proc_stat)) == 0.5
    assert cpu_utilization(first, first) is None
    assert cpu_utilization(None, first) is None
