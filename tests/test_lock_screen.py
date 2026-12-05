from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import pytest

from studio.lock_screen.service import LockScreenThemeService
from studio.power import extension_manager


def _helper_module():
    path = Path(__file__).parents[1] / "packaging" / "lock-screen-helper.py"
    spec = importlib.util.spec_from_file_location("lock_screen_helper", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _service(tmp_path: Path) -> tuple[LockScreenThemeService, Path]:
    modes = tmp_path / "modes"
    modes.mkdir()
    mode = modes / "zorin.json"
    mode.write_text(json.dumps({"themeResourceName": "theme/ZorinBlue-Light/gnome-shell-theme.gresource", "other": {"keep": True}}), encoding="utf-8")
    service = LockScreenThemeService(mode_dirs=(modes,), data_dir=tmp_path / "data")
    service._themes = lambda current: (current, "theme/ZorinBlue-Light/gnome-shell-theme.gresource", "theme/ZorinBlue-Dark/gnome-shell-theme.gresource")  # type: ignore[method-assign]
    return service, mode


def test_lock_screen_theme_preserves_json_and_restores(tmp_path: Path) -> None:
    service, mode = _service(tmp_path)
    applied = service.apply("dark")
    assert applied.current_resource.endswith("ZorinBlue-Dark/gnome-shell-theme.gresource")
    assert json.loads(mode.read_text(encoding="utf-8"))["other"] == {"keep": True}
    restored = service.restore()
    assert restored.current_resource.endswith("ZorinBlue-Light/gnome-shell-theme.gresource")


def test_unsupported_mode_is_read_only(tmp_path: Path) -> None:
    service = LockScreenThemeService(mode_dirs=(tmp_path / "missing",), data_dir=tmp_path / "data")
    assert service.inspect().supported is False


def test_restore_preserves_package_updates_and_ignores_untrusted_backup(tmp_path: Path) -> None:
    service, mode = _service(tmp_path)
    service.apply("dark")
    mode.write_text(json.dumps({
        "themeResourceName": "theme/ZorinBlue-Dark/gnome-shell-theme.gresource",
        "newPackageField": True,
    }), encoding="utf-8")
    state = json.loads(service.state_path.read_text(encoding="utf-8"))
    state["backup_path"] = "/tmp/desktop-studio-must-not-read.json"
    service.state_path.write_text(json.dumps(state), encoding="utf-8")
    restored = service.restore()
    payload = json.loads(mode.read_text(encoding="utf-8"))
    assert restored.current_resource.endswith("ZorinBlue-Light/gnome-shell-theme.gresource")
    assert payload["newPackageField"] is True


def test_injected_writer_is_local_only_for_fixtures(tmp_path: Path) -> None:
    modes = tmp_path / "modes"
    modes.mkdir()
    mode = modes / "zorin.json"
    mode.write_text(json.dumps({"themeResourceName": "theme/base/gnome-shell-theme.gresource"}), encoding="utf-8")
    service = LockScreenThemeService(mode_dirs=(modes,), data_dir=tmp_path / "data", helper_path=tmp_path / "missing-helper")
    service._themes = lambda current: (current, "theme/base/gnome-shell-theme.gresource", "theme/base-dark/gnome-shell-theme.gresource")  # type: ignore[method-assign]
    assert service.can_write(service.inspect()) is True  # injected test directories use atomic local writes


def test_production_writer_is_read_only_without_trusted_helper(tmp_path: Path, monkeypatch) -> None:
    service, mode = _service(tmp_path)
    service._injected_mode_dirs = False
    service._mode_path = lambda: mode  # type: ignore[method-assign]
    service._gnome_version = lambda: "46"  # type: ignore[method-assign]
    assert service.can_write(service.inspect()) is False
    called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("privileged command must not start")

    monkeypatch.setattr("studio.lock_screen.service.run_command", fail_if_called)
    with pytest.raises(PermissionError, match="trusted lock-screen helper"):
        service.apply("dark")
    assert called is False


def test_helper_rejects_paths_symlinks_and_untrusted_directories(tmp_path: Path, monkeypatch) -> None:
    helper = _helper_module()
    mode_dir = tmp_path / "modes"
    shell_root = tmp_path / "shell"
    mode_dir.mkdir()
    shell_root.mkdir()
    mode = mode_dir / "demo.json"
    mode.write_text(json.dumps({"themeResourceName": "theme/base/gnome-shell-theme.gresource"}), encoding="utf-8")
    resource = shell_root / "theme/base/gnome-shell-theme.gresource"
    resource.parent.mkdir(parents=True)
    resource.write_bytes(b"resource")
    trusted = helper._trusted_directory
    monkeypatch.setattr(helper, "_trusted_directory", lambda _path: True)
    monkeypatch.setattr(helper, "MODE_DIRS", (mode_dir,))
    monkeypatch.setattr(helper, "SHELL_ROOTS", (shell_root,))
    with pytest.raises(ValueError, match="root-owned"):
        helper._mode_path("demo.json")
    with pytest.raises(ValueError, match="missing or ambiguous"):
        helper._resource_path("theme/base/gnome-shell-theme.gresource")
    with pytest.raises(ValueError):
        helper._resource_path("../gnome-shell-theme.gresource")
    mode.unlink()
    mode.symlink_to(tmp_path / "elsewhere.json")
    with pytest.raises(ValueError):
        helper._mode_path("demo.json")
    monkeypatch.setattr(helper, "_trusted_directory", trusted)
    assert helper._trusted_directory(tmp_path) is False


def test_shell_theme_resource_accepts_gnome_canonical_css_path(monkeypatch, tmp_path: Path) -> None:
    from studio.lock_screen import service as lock_service

    monkeypatch.setattr(lock_service, "which_binary", lambda name: "/usr/bin/gresource" if name == "gresource" else None)
    monkeypatch.setattr(lock_service, "run_command", lambda *_args, **_kwargs: type("Result", (), {"ok": True, "stdout": "/org/gnome/shell/theme/gnome-shell.css\n"})())
    assert lock_service.LockScreenThemeService._resource_is_shell_theme(tmp_path / "gnome-shell-theme.gresource") is True


def test_helper_fails_closed_without_gresource(monkeypatch, tmp_path: Path) -> None:
    helper = _helper_module()
    resource = tmp_path / "gnome-shell-theme.gresource"
    resource.write_bytes(b"not-a-resource")
    monkeypatch.setattr(helper, "GRESOURCE", tmp_path / "missing-gresource")
    assert helper._is_shell_theme(resource) is False


def test_lock_power_config_rejects_malformed_values(tmp_path: Path, monkeypatch) -> None:
    config = tmp_path / "lock-power.json"
    monkeypatch.setattr(extension_manager, "lock_power_config_path", lambda: config)
    config.write_text(json.dumps({"schema_version": 1, "enabled": "yes", "hibernate": True}), encoding="utf-8")
    assert extension_manager.read_lock_power_config() == {}
    config.write_text(json.dumps({"schema_version": 1, "enabled": True, "hibernate": "yes", "labels": {"reboot": "x" * 100}}), encoding="utf-8")
    value = extension_manager.read_lock_power_config()
    assert value["enabled"] is True
    assert "hibernate" not in value
    assert len(value["labels"]["reboot"]) == 80


def test_managed_extension_refuses_system_uuid(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "metadata.json").write_text(json.dumps({"uuid": extension_manager.LOCK_POWER_EXT_UUID}), encoding="utf-8")
    system = tmp_path / "system"
    (system / extension_manager.LOCK_POWER_EXT_UUID).mkdir(parents=True)
    monkeypatch.setattr(extension_manager, "system_extensions_dir", lambda: system)
    ok, message = extension_manager.install_lock_power_extension(source_dir=source, target_dir=tmp_path / "user")
    assert not ok
    assert "system extension" in message
