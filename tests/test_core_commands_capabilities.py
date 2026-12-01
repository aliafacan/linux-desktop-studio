"""Unit tests for studio.core.commands and studio.core.capabilities."""

from __future__ import annotations

import sys

import pytest

from studio.core.capabilities import clear_capabilities_cache, detect_capabilities
from studio.core.commands import run_command, which_binary


def test_run_command_rejects_string_or_empty_argv() -> None:
    with pytest.raises(ValueError):
        run_command("echo hello")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        run_command([])
    with pytest.raises(ValueError):
        run_command(["   "])


def test_run_command_missing_binary() -> None:
    res = run_command(["definitely-not-a-real-binary-xyz123"])
    assert not res.ok
    assert res.missing_binary is True
    assert res.returncode == 127


def test_run_command_success_and_redaction() -> None:
    res = run_command([sys.executable, "-c", "print('token=supersecret123')"])
    assert res.ok
    assert res.returncode == 0
    assert "supersecret123" not in res.stdout
    assert "[REDACTED]" in res.stdout


def test_run_command_timeout() -> None:
    res = run_command([sys.executable, "-c", "import time; time.sleep(2)"], timeout=0.05)
    assert not res.ok
    assert res.timed_out is True
    assert res.returncode == 124


def test_which_binary_finds_python() -> None:
    assert which_binary(sys.executable) == sys.executable
    assert which_binary("nonexistent-bin-9999") is None


def test_detect_capabilities_returns_structured_snapshot_and_caches(monkeypatch) -> None:
    clear_capabilities_cache()
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "zorin:GNOME")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")

    caps1 = detect_capabilities(force_refresh=True)
    assert caps1.desktop_environment == "zorin:GNOME"
    assert caps1.session_type == "x11"
    assert isinstance(caps1.to_dict(), dict)

    # Cached result should be returned without force_refresh
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    caps2 = detect_capabilities(force_refresh=False)
    assert caps2.session_type == "x11"

    caps3 = detect_capabilities(force_refresh=True)
    assert caps3.session_type == "wayland"
