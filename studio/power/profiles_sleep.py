"""Power profiles, sleep/screen timers, and hibernation readiness classification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from studio.core.commands import run_command, which_binary
from studio.desktop_settings.service import GSettingsAdapter, GioGSettingsAdapter

HibernateReadiness = Literal[
    "ready",
    "config_required",
    "auth_required",
    "unsupported",
    "unverified",
]

VALID_POWER_PROFILES: tuple[str, ...] = ("power-saver", "balanced", "performance")


@dataclass(frozen=True)
class PowerProfileStatus:
    backend: str  # power-profiles-daemon | tlp | none
    active_profile: str | None
    available_profiles: tuple[str, ...]
    conflict_note: str = ""


def get_power_profile_status() -> PowerProfileStatus:
    """Detect active power profile backend (PPD vs TLP) without modifying packages."""
    has_ppd = which_binary("powerprofilesctl") is not None
    has_tlp = which_binary("tlp") is not None or which_binary("tlp-stat") is not None

    if has_ppd and has_tlp:
        return PowerProfileStatus(
            backend="tlp+ppd-conflict",
            active_profile=None,
            available_profiles=(),
            conflict_note="Both power-profiles-daemon and TLP detected; profile switching disabled to avoid conflict.",
        )

    if has_ppd:
        res_get = run_command(["powerprofilesctl", "get"], timeout=3.0)
        res_list = run_command(["powerprofilesctl", "list"], timeout=3.0)
        active = res_get.stdout.strip() if res_get.ok and res_get.stdout.strip() else None
        avail: list[str] = []
        if res_list.ok:
            for line in res_list.stdout.splitlines():
                stripped = line.strip().lstrip("*").strip().rstrip(":")
                if stripped in VALID_POWER_PROFILES and stripped not in avail:
                    avail.append(stripped)
        if not avail and active in VALID_POWER_PROFILES:
            avail = list(VALID_POWER_PROFILES)
        return PowerProfileStatus(
            backend="power-profiles-daemon",
            active_profile=active,
            available_profiles=tuple(avail),
        )

    if has_tlp:
        return PowerProfileStatus(
            backend="tlp",
            active_profile=None,
            available_profiles=(),
            conflict_note="Managed by TLP.",
        )

    return PowerProfileStatus(backend="none", active_profile=None, available_profiles=())


def set_power_profile(profile: str) -> tuple[bool, str]:
    if profile not in VALID_POWER_PROFILES:
        return False, f"Invalid power profile: {profile}"
    status = get_power_profile_status()
    if status.backend != "power-profiles-daemon":
        return False, status.conflict_note or "power-profiles-daemon is not active on this system."
    res = run_command(["powerprofilesctl", "set", profile], timeout=5.0)
    if res.ok:
        return True, f"Power profile set to {profile}"
    return False, (res.stderr or res.stdout or "Failed to set power profile").strip()


@dataclass(frozen=True)
class SleepTimerSettings:
    idle_delay_sec: int | None
    ac_sleep_type: str | None
    ac_sleep_timeout_sec: int | None
    battery_sleep_type: str | None
    battery_sleep_timeout_sec: int | None


_SLEEP_KEYS: tuple[tuple[str, str, str], ...] = (
    ("idle_delay_sec", "org.gnome.desktop.session", "idle-delay"),
    ("ac_sleep_type", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-ac-type"),
    ("ac_sleep_timeout_sec", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-ac-timeout"),
    ("battery_sleep_type", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-battery-type"),
    ("battery_sleep_timeout_sec", "org.gnome.settings-daemon.plugins.power", "sleep-inactive-battery-timeout"),
)


def get_sleep_timer_settings(adapter: GSettingsAdapter | None = None) -> SleepTimerSettings:
    gs = adapter or GioGSettingsAdapter()
    vals: dict[str, object] = {}
    for field_name, schema, key in _SLEEP_KEYS:
        if gs.has_schema(schema) and gs.has_key(schema, key):
            vals[field_name] = gs.get_value(schema, key)
        else:
            vals[field_name] = None
    return SleepTimerSettings(
        idle_delay_sec=vals["idle_delay_sec"] if isinstance(vals["idle_delay_sec"], int) else None,
        ac_sleep_type=str(vals["ac_sleep_type"]) if vals["ac_sleep_type"] is not None else None,
        ac_sleep_timeout_sec=vals["ac_sleep_timeout_sec"] if isinstance(vals["ac_sleep_timeout_sec"], int) else None,
        battery_sleep_type=str(vals["battery_sleep_type"]) if vals["battery_sleep_type"] is not None else None,
        battery_sleep_timeout_sec=vals["battery_sleep_timeout_sec"] if isinstance(vals["battery_sleep_timeout_sec"], int) else None,
    )


def classify_hibernate_readiness(
    *,
    can_hibernate: str | None,
    has_resume_param: bool,
    swap_sufficient: bool,
    secure_boot_enabled: bool | None,
) -> HibernateReadiness:
    """Classify hibernation readiness without assuming RAM<=swap alone guarantees success."""
    norm = (can_hibernate or "").strip().lower()
    if norm == "yes":
        return "ready"
    if norm == "challenge":
        return "auth_required"
    if norm in ("no", "na"):
        if not has_resume_param or not swap_sufficient or secure_boot_enabled:
            return "config_required"
        return "unsupported"
    return "unverified"
