from __future__ import annotations

import subprocess
from types import SimpleNamespace

from desktop_layouts import DesktopLayoutService, LayoutError


def test_desktop_layout_service_capture_and_restore(tmp_path, monkeypatch):
    (tmp_path / "app1.desktop").write_text("[Desktop Entry]\n", encoding="utf-8")
    (tmp_path / ".hidden").write_text("ignored", encoding="utf-8")

    monkeypatch.setattr(DesktopLayoutService, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(DesktopLayoutService, "_detect_desktop_dir", lambda self: tmp_path)

    commands = []

    def fake_run(cmd, capture_output=True, text=True, timeout=10, check=False):
        commands.append(cmd)
        if cmd[:2] == ["gio", "info"]:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="attributes:\n  metadata::nautilus-icon-position: 120,240\n", stderr=""
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    svc = DesktopLayoutService()
    snap = svc.capture_current_layout()
    assert snap.found_count == 1
    assert snap.layout == {"app1.desktop": "120,240"}

    restored = svc.restore_layout({"app1.desktop": "120,240", "missing.desktop": "10,20"})
    assert restored == 1
    assert any(c[:2] == ["gio", "set"] for c in commands)
    assert any(c[:2] == ["pkill", "-f"] for c in commands)


def test_desktop_layout_service_raises_when_no_coordinates(tmp_path, monkeypatch):
    monkeypatch.setattr(DesktopLayoutService, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(DesktopLayoutService, "_detect_desktop_dir", lambda self: tmp_path)
    svc = DesktopLayoutService()
    try:
        svc.capture_current_layout()
        assert False, "Expected LayoutError"
    except LayoutError as exc:
        assert str(exc) == "NO_COORD"
