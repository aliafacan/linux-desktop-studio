"""Regression tests ensuring TR and EN translation catalogs stay in sync."""

from __future__ import annotations

from i18n import TRANSLATIONS, t


def test_tr_and_en_translation_keys_match() -> None:
    tr_keys = set(TRANSLATIONS["tr"].keys())
    en_keys = set(TRANSLATIONS["en"].keys())
    assert tr_keys == en_keys
    for lang in ("tr", "en"):
        for k, v in TRANSLATIONS[lang].items():
            assert isinstance(v, str) and v.strip(), f"Empty translation for {lang}.{k}"
    assert t("en", "nav_extensions") == "GNOME Extensions"
    assert t("tr", "nav_extensions") == "GNOME Eklentileri"
