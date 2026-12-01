"""Unit tests for Flatpak Permission Manager."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from studio.permissions.flatpak import (
    apply_user_override,
    get_app_permissions,
    parse_flatpak_permissions_ini,
    preview_override_change,
    reset_user_overrides,
    validate_flatpak_app_id,
)


def test_validate_flatpak_app_id_rejects_invalid_and_accepts_valid() -> None:
    assert validate_flatpak_app_id("org.gnome.Calculator") == "org.gnome.Calculator"
    with pytest.raises(ValueError):
        validate_flatpak_app_id("../evil")
    with pytest.raises(ValueError):
        validate_flatpak_app_id("no_dots")


def test_parse_flatpak_permissions_and_risky_classification(monkeypatch) -> None:
    manifest = "[Context]\nsockets=wayland;x11;\nfilesystems=xdg-documents;\n[Environment]\nFOO=bar\n"
    override = "[Context]\nfilesystems=host;\n"

    monkeypatch.setattr("studio.permissions.flatpak.which_binary", lambda _n: "/usr/bin/flatpak")

    def fake_run(argv, **_kwargs):
        if "--show-permissions" in argv:
            return SimpleNamespace(ok=True, stdout=manifest, stderr="")
        if "--show" in argv:
            return SimpleNamespace(ok=True, stdout=override, stderr="")
        return SimpleNamespace(ok=True, stdout="", stderr="")

    monkeypatch.setattr("studio.permissions.flatpak.run_command", fake_run)
    snap = get_app_permissions("org.gnome.Calculator")
    assert snap.has_user_overrides is True
    assert "host" in snap.filesystems
    assert "filesystem=host" in snap.risky_flags
    assert "socket=x11" in snap.risky_flags
    assert snap.env_vars == {"FOO": "bar"}


def test_preview_apply_and_reset_user_overrides(monkeypatch) -> None:
    prev = preview_override_change("org.gnome.Calculator", category="filesystem", value="host", allow=True)
    assert prev.risky is True
    assert prev.argv == ("flatpak", "override", "--user", "--filesystem=host", "org.gnome.Calculator")

    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **_kwargs):
        calls.append(tuple(argv))
        return SimpleNamespace(ok=True, stdout="", stderr="")

    monkeypatch.setattr("studio.permissions.flatpak.run_command", fake_run)
    ok_apply, _ = apply_user_override(prev)
    assert ok_apply
    ok_reset, _ = reset_user_overrides("org.gnome.Calculator")
    assert ok_reset
    assert calls[1] == ("flatpak", "override", "--user", "--reset", "org.gnome.Calculator")

    parsed = parse_flatpak_permissions_ini("[Context]\nshared=network;\n")
    assert parsed["Context"]["shared"] == "network;"
