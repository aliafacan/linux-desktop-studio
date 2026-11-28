from __future__ import annotations

import json
import layout_store
from layout_store import LayoutRecord, LayoutStore


def test_layout_store_save_load_rename_delete_contract(tmp_path, monkeypatch):
    fake_path = tmp_path / "zorin-desktop-studio" / "layouts.json"
    monkeypatch.setattr(layout_store, "LAYOUTS_PATH", fake_path)

    store = LayoutStore()
    assert store.save_path == fake_path
    assert store.load_all() == []

    rec1 = store.save_layout("Work Layout", {"app.desktop": "100,200"})
    assert isinstance(rec1, LayoutRecord)
    assert rec1.key == "work-layout"
    assert rec1.item_count == 1
    assert fake_path.is_file()

    # Duplicate slug gets -1 suffix
    rec2 = store.save_layout("Work Layout", {"a.desktop": "10,20", "b.desktop": "30,40"})
    assert rec2.key == "work-layout-1"
    assert rec2.item_count == 2

    raw = json.loads(fake_path.read_text(encoding="utf-8"))
    assert set(raw.keys()) == {"work-layout", "work-layout-1"}
    assert raw["work-layout"]["layout"] == {"app.desktop": "100,200"}

    loaded = store.get_layout("work-layout")
    assert loaded is not None
    assert loaded.name == "Work Layout"

    renamed = store.rename_layout("work-layout", "Office")
    assert renamed.name == "Office"
    assert store.get_layout("work-layout").name == "Office"

    store.delete_layout("work-layout")
    assert store.get_layout("work-layout") is None
    assert len(store.load_all()) == 1
