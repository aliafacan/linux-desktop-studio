#!/usr/bin/env python3
"""Kullanıcı tercihleri yükleme ve kaydetme."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import locale
import os


CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "zorin-icon-settings")
CONFIG_PATH = os.path.join(CONFIG_DIR, "settings.json")
SUPPORTED_LANGUAGES = {"tr", "en"}
SUPPORTED_THEMES = {"system", "dark", "light"}
SUPPORTED_SCALES = {"90", "100", "110", "125"}
DISK_HEALTH_INTERVALS = (0, 15, 30, 60, 180)


@dataclass
class AppPreferences:
    language: str
    theme: str = "system"
    scale: str = "100"
    startup_layout_key: str | None = None
    disk_health_interval: int = 0
    disk_health_notifications: bool = False
    start_page: str = "overview"
    remember_last_page: bool = False
    last_page: str = "overview"
    remember_window_size: bool = True
    window_width: int = 1040
    window_height: int = 680
    list_density: str = "normal"
    sidebar_mode: str = "auto"
    notify_success: bool = True
    notify_info: bool = True
    notify_timeout_sec: int = 4
    notify_dedupe: bool = True
    disk_health_no_wakeup: bool = False
    redact_diagnostic_reports: bool = True


class PreferencesStore:
    def load(self) -> AppPreferences:
        defaults = AppPreferences(
            language=self._default_language(),
            theme="system",
            scale="100",
        )

        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, ValueError, TypeError):
            return defaults

        if not isinstance(raw, dict):
            return defaults

        language = raw.get("language", defaults.language)
        theme = raw.get("theme", defaults.theme)
        scale = str(raw.get("scale", defaults.scale))
        startup_layout_key = raw.get("startup_layout_key")
        if language not in SUPPORTED_LANGUAGES:
            language = defaults.language
        if theme not in SUPPORTED_THEMES:
            theme = defaults.theme
        if scale not in SUPPORTED_SCALES:
            scale = defaults.scale

        interval = raw.get("disk_health_interval", 0)
        notifications = raw.get("disk_health_notifications", False)
        start_page = str(raw.get("start_page", "overview") or "overview")
        last_page = str(raw.get("last_page", "overview") or "overview")
        list_density = raw.get("list_density", "normal")
        if list_density not in {"compact", "normal"}:
            list_density = "normal"
        sidebar_mode = raw.get("sidebar_mode", "auto")
        if sidebar_mode not in {"auto", "expanded", "compact"}:
            sidebar_mode = "auto"
        timeout_sec = raw.get("notify_timeout_sec", 4)
        if not isinstance(timeout_sec, int) or not (2 <= timeout_sec <= 15):
            timeout_sec = 4
        win_w = raw.get("window_width", 1040)
        win_h = raw.get("window_height", 680)
        return AppPreferences(
            language=language,
            theme=theme,
            scale=scale,
            startup_layout_key=startup_layout_key,
            disk_health_interval=interval if type(interval) is int and interval in DISK_HEALTH_INTERVALS else 0,
            disk_health_notifications=notifications is True,
            start_page=start_page,
            remember_last_page=bool(raw.get("remember_last_page", False)),
            last_page=last_page,
            remember_window_size=bool(raw.get("remember_window_size", True)),
            window_width=win_w if isinstance(win_w, int) and win_w >= 640 else 1040,
            window_height=win_h if isinstance(win_h, int) and win_h >= 480 else 680,
            list_density=list_density,
            sidebar_mode=sidebar_mode,
            notify_success=bool(raw.get("notify_success", True)),
            notify_info=bool(raw.get("notify_info", True)),
            notify_timeout_sec=timeout_sec,
            notify_dedupe=bool(raw.get("notify_dedupe", True)),
            disk_health_no_wakeup=bool(raw.get("disk_health_no_wakeup", False)),
            redact_diagnostic_reports=bool(raw.get("redact_diagnostic_reports", True)),
        )

    def save(self, preferences: AppPreferences) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
            json.dump(asdict(preferences), handle, ensure_ascii=False, indent=2)

    def _default_language(self) -> str:
        system_locale, _ = locale.getlocale()
        if system_locale and system_locale.lower().startswith("tr"):
            return "tr"
        return "en"
