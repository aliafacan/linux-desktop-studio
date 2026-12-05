from __future__ import annotations

import json
from pathlib import Path

from studio.lock_screen.service import LockScreenThemeService
from studio.power import extension_manager


def _service(tmp_path: Path) -> tuple[LockScreenThemeService, Path]:
    modes = tmp_path / "modes"
    modes.mkdir()
    mode = modes / "zorin.json"
    mode.write_text(json.dumps({"themeResourceName": "theme/ZorinGrey-Light/gnome-shell-theme.gresource", "other": {"keep": True}}), encoding="utf-8")
    service = LockScreenThemeService(mode_dirs=(modes,), data_dir=tmp_path / "data")
    service._themes = lambda current: (current, "theme/ZorinGrey-Light/gnome-shell-theme.gresource", "theme/ZorinBlue-Dark/gnome-shell-theme.gresource")  # type: ignore[method-assign]
    return service, mode


def test_lock_screen_theme_preserves_json_and_restores(tmp_path: Path) -> None:
    service, mode = _service(tmp_path)
    applied = service.apply("dark")
    assert applied.current_resource.endswith("ZorinBlue-Dark/gnome-shell-theme.gresource")
    assert json.loads(mode.read_text(encoding="utf-8"))["other"] == {"keep": True}
    restored = service.restore()
    assert restored.current_resource.endswith("ZorinGrey-Light/gnome-shell-theme.gresource")


def test_unsupported_mode_is_read_only(tmp_path: Path) -> None:
    service = LockScreenThemeService(mode_dirs=(tmp_path / "missing",), data_dir=tmp_path / "data")
    assert service.inspect().supported is False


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
