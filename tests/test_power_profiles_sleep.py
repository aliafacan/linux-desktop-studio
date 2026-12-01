"""Unit tests for power profiles, sleep timers, and hibernate readiness classification."""

from __future__ import annotations

from types import SimpleNamespace

from studio.power.profiles_sleep import (
    classify_hibernate_readiness,
    get_power_profile_status,
    get_sleep_timer_settings,
    set_power_profile,
)
from tests.test_desktop_settings import FakeGSettingsAdapter


def test_power_profile_detects_tlp_ppd_conflict(monkeypatch) -> None:
    monkeypatch.setattr(
        "studio.power.profiles_sleep.which_binary",
        lambda name: f"/usr/bin/{name}" if name in ("powerprofilesctl", "tlp") else None,
    )
    status = get_power_profile_status()
    assert status.backend == "tlp+ppd-conflict"
    ok, msg = set_power_profile("balanced")
    assert not ok
    assert "conflict" in msg.lower()


def test_power_profile_get_and_set_with_ppd(monkeypatch) -> None:
    monkeypatch.setattr(
        "studio.power.profiles_sleep.which_binary",
        lambda name: "/usr/bin/powerprofilesctl" if name == "powerprofilesctl" else None,
    )

    def fake_run(argv, **_kwargs):
        if argv == ["powerprofilesctl", "get"]:
            return SimpleNamespace(ok=True, stdout="balanced\n", stderr="")
        if argv == ["powerprofilesctl", "list"]:
            return SimpleNamespace(ok=True, stdout="  performance:\n* balanced:\n  power-saver:\n", stderr="")
        if argv == ["powerprofilesctl", "set", "power-saver"]:
            return SimpleNamespace(ok=True, stdout="", stderr="")
        return SimpleNamespace(ok=False, stdout="", stderr="err")

    monkeypatch.setattr("studio.power.profiles_sleep.run_command", fake_run)
    status = get_power_profile_status()
    assert status.backend == "power-profiles-daemon"
    assert status.active_profile == "balanced"
    assert "power-saver" in status.available_profiles

    ok, _ = set_power_profile("power-saver")
    assert ok


def test_get_sleep_timer_settings_and_hibernate_classification() -> None:
    adapter = FakeGSettingsAdapter(
        {
            "org.gnome.desktop.session": {"idle-delay": 300},
            "org.gnome.settings-daemon.plugins.power": {
                "sleep-inactive-ac-type": "nothing",
                "sleep-inactive-ac-timeout": 3600,
                "sleep-inactive-battery-type": "suspend",
                "sleep-inactive-battery-timeout": 900,
            },
        }
    )
    timers = get_sleep_timer_settings(adapter=adapter)
    assert timers.idle_delay_sec == 300
    assert timers.battery_sleep_type == "suspend"
    assert timers.battery_sleep_timeout_sec == 900

    assert classify_hibernate_readiness(
        can_hibernate="yes", has_resume_param=True, swap_sufficient=True, secure_boot_enabled=False
    ) == "ready"
    assert classify_hibernate_readiness(
        can_hibernate="challenge", has_resume_param=True, swap_sufficient=True, secure_boot_enabled=False
    ) == "auth_required"
    assert classify_hibernate_readiness(
        can_hibernate="no", has_resume_param=False, swap_sufficient=True, secure_boot_enabled=False
    ) == "config_required"
    assert classify_hibernate_readiness(
        can_hibernate="na", has_resume_param=True, swap_sufficient=True, secure_boot_enabled=False
    ) == "unsupported"
    assert classify_hibernate_readiness(
        can_hibernate=None, has_resume_param=True, swap_sufficient=True, secure_boot_enabled=False
    ) == "unverified"
