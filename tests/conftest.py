"""Global pytest isolation so tests never write to the real user's config/data directories."""

from __future__ import annotations

import os
from pathlib import Path
import pytest


@pytest.fixture(autouse=True)
def _isolate_xdg_and_user_stores(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path_factory.mktemp("xdg_iso")
    cfg = base / "xdg_config"
    data = base / "xdg_data"
    state = base / "xdg_state"
    cache = base / "xdg_cache"
    for d in (cfg, data, state, cache):
        d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))

    import preferences
    monkeypatch.setattr(preferences, "CONFIG_DIR", str(cfg / "zorin-icon-settings"))
    monkeypatch.setattr(preferences, "CONFIG_PATH", str(cfg / "zorin-icon-settings" / "settings.json"))

    from studio.core import history as history_mod
    if hasattr(history_mod, "DEFAULT_HISTORY_PATH"):
        monkeypatch.setattr(history_mod, "DEFAULT_HISTORY_PATH", data / "zorin-icon-settings" / "history.json")
