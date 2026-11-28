from __future__ import annotations

import subprocess
import pytest

from backend import BackendError, IconSettingsBackend
from constants import IconValues


SAMPLE_ENUMS = """
var ICON_SIZE = {'tiny': 36, 'small': 48, 'standard': 64, 'large': 96};
var ICON_WIDTH = {'tiny': 70, 'small': 90, 'standard': 120, 'large': 160};
var ICON_HEIGHT = {'tiny': 70, 'small': 90, 'standard': 106, 'large': 140};
"""


def test_icon_settings_backend_reads_and_writes_enums(tmp_path, monkeypatch):
    enums_file = tmp_path / "enums.js"
    enums_file.write_text(SAMPLE_ENUMS, encoding="utf-8")

    monkeypatch.setattr(IconSettingsBackend, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(IconSettingsBackend, "_resolve_enums_path", lambda self: str(enums_file))
    monkeypatch.setattr(IconSettingsBackend, "_resolve_schema_xml_path", lambda self: None)

    current_setting = {"value": "standard"}

    def fake_run(cmd, check=False):
        if cmd[:2] == ["gsettings", "get"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"'{current_setting['value']}'\n", stderr="")
        if cmd[:2] == ["gsettings", "set"]:
            current_setting["value"] = cmd[4]
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if cmd[:2] == ["gsettings", "range"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="'standard'\n'custom'\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(IconSettingsBackend, "_run_command", lambda self, cmd, check=False: fake_run(cmd, check))

    backend = IconSettingsBackend()
    state = backend.load_state()
    assert state.active_setting == "standard"
    assert state.effective_values == IconValues(size=64, width=120, height=106)

    new_vals = IconValues(size=72, width=130, height=115)
    committed = backend.commit(new_vals)
    assert committed.active_setting == "custom"
    assert committed.effective_values == new_vals

    maps = backend.read_value_maps()
    assert maps["ICON_SIZE"]["custom"] == 72
    assert maps["ICON_WIDTH"]["custom"] == 130
    assert maps["ICON_HEIGHT"]["custom"] == 115


def test_icon_settings_backend_raises_when_enums_missing(monkeypatch):
    monkeypatch.setattr(IconSettingsBackend, "_detect_host_bridge", lambda self: False)
    monkeypatch.setattr(IconSettingsBackend, "_path_exists", lambda self, path: False)
    monkeypatch.setattr("glob.glob", lambda pattern: [])

    with pytest.raises(BackendError):
        IconSettingsBackend()
