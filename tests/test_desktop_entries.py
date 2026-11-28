from __future__ import annotations

import stat

from desktop_entries import DesktopEntryStore


def test_desktop_entry_store_list_load_save_and_rename(tmp_path, monkeypatch):
    monkeypatch.setattr(DesktopEntryStore, "_detect_desktop_dir", lambda self: tmp_path)
    sample = tmp_path / "sample.desktop"
    sample.write_text(
        "[Desktop Entry]\nType=Application\nName=Sample App\nIcon=sample-icon\nExec=/usr/bin/true\nComment=Old\n",
        encoding="utf-8",
    )
    sample.chmod(0o755)

    store = DesktopEntryStore()
    entries = store.list_entries()
    assert len(entries) == 1
    assert entries[0].display_name == "Sample App"

    updated = store.save_entry(
        original_path=str(sample),
        file_name="renamed",
        display_name="Renamed App",
        icon="new-icon",
        exec_command="/usr/bin/echo ok",
        comment="Updated",
    )
    assert updated.file_name == "renamed.desktop"
    assert updated.display_name == "Renamed App"
    assert not sample.exists()
    new_path = tmp_path / "renamed.desktop"
    assert new_path.exists()
    assert stat.S_IMODE(new_path.stat().st_mode) == 0o755
