from __future__ import annotations

import preferences
from preferences import AppPreferences, PreferencesStore
from studio.ui.navigation import DESTINATIONS, FOOTER_ITEMS, NAV_GROUPS, PAGE_ORDER, resolve_destination
from studio.ui.theme_bridge import build_studio_css, resolve_theme_mode, scale_factor


def test_navigation_structure_complete():
    destination_keys = [item.key for item in DESTINATIONS]
    assert destination_keys == [
        "overview",
        "system_information",
        "desktop_settings",
        "desktop_layout",
        "extensions",
        "applications",
        "startup_services",
        "power",
        "disk_health",
        "maintenance_diagnostics",
        "profiles",
        "history",
        "settings",
        "help",
    ]
    assert [item.key for item in FOOTER_ITEMS] == ["settings", "help"]
    assert list(PAGE_ORDER) == [
        "overview", "system_information", "desktop_settings", "icon_settings", "launchers",
        "layouts", "extensions", "applications", "startup", "services", "permissions", "power",
        "maintenance", "diagnostics", "profiles", "history", "help", "disk_health",
    ]
    assert all(resolve_destination(key) is not None for key in PAGE_ORDER if key != "help")
    assert resolve_destination("help").key == "help"


def test_theme_bridge_builds_desktop_studio_css():
    assert scale_factor("90") == 0.9
    assert scale_factor("100") == 1.0
    assert scale_factor("110") == 1.1
    assert scale_factor("125") == 1.25
    assert resolve_theme_mode("dark") == "dark"
    assert resolve_theme_mode("light") == "light"

    css_light = build_studio_css("light", "100")
    css_dark = build_studio_css("dark", "125")
    assert "#1A5FB4" in css_light
    assert "#63B3ED" in css_dark
    assert ".kit-sidebar" in css_light
    assert ".kit-nav-btn" in css_dark


def test_preferences_store_supports_system_theme_and_scale(tmp_path, monkeypatch):
    cfg_dir = tmp_path / "zorin-icon-settings"
    cfg_path = cfg_dir / "settings.json"
    monkeypatch.setattr(preferences, "CONFIG_DIR", str(cfg_dir))
    monkeypatch.setattr(preferences, "CONFIG_PATH", str(cfg_path))

    store = PreferencesStore()
    loaded = store.load()
    assert loaded.theme == "system"
    assert loaded.scale == "100"

    store.save(AppPreferences(language="en", theme="light", scale="125", startup_layout_key="work"))
    reloaded = store.load()
    assert reloaded.language == "en"
    assert reloaded.theme == "light"
    assert reloaded.scale == "125"
    assert reloaded.startup_layout_key == "work"
