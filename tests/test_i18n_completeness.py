"""Regression tests ensuring TR and EN translation catalogs stay in sync."""

from __future__ import annotations

from i18n import TRANSLATIONS, t, translate_backend_message, translate_status


def test_tr_and_en_translation_keys_match() -> None:
    tr_keys = set(TRANSLATIONS["tr"].keys())
    en_keys = set(TRANSLATIONS["en"].keys())
    assert tr_keys == en_keys
    for lang in ("tr", "en"):
        for k, v in TRANSLATIONS[lang].items():
            assert isinstance(v, str) and v.strip(), f"Empty translation for {lang}.{k}"
    assert t("en", "nav_extensions") == "GNOME Extensions"
    assert t("tr", "nav_extensions") == "GNOME Eklentileri"


def test_navigation_tabs_and_status_catalog_are_paired() -> None:
    for key in (
        "nav_desktop_layout", "nav_startup_services", "nav_maintenance_diagnostics",
        "tab_icons", "tab_shortcuts", "tab_layouts", "tab_installed", "tab_permissions",
        "tab_startup", "tab_services", "tab_health", "tab_diagnostics",
        "status_success", "status_failed", "status_partial", "status_rolled_back", "status_skipped",
    ):
        assert t("tr", key) != key
        assert t("en", key) != key


def test_backend_status_and_error_translation() -> None:
    assert translate_status("tr", "rolled_back") == "Geri Alındı"
    assert translate_status("en", "failed") == "Failed"
    assert "Erişim reddedildi" in translate_backend_message("tr", "Permission denied: settings")
    assert "File could not be read" in translate_backend_message("en", "File not found: x")
