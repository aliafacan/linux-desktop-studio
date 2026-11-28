# Architecture

Zorin Desktop Studio v3.0.0 is a modular Python 3.10+ / GTK3 desktop suite built on Zorin UI Kit (`brand="desktop-studio"`, MIT):

- **Entrypoints**: `main.py` (`--restore-startup-layout`, `--watch-desktop`, `--page <key>`, `--integration-capabilities`) and `zorin-icon-settings.py`.
- **Legacy Shims**: `layout_store.py`, `autostart.py`, `desktop_layouts.py`, `desktop_entries.py`, `preferences.py`, `backend.py`, `desktop_watcher.py` preserve existing contracts and file formats.
- **Core (`studio/core/`)**: `atomic_io.py`, `redaction.py`, `history.py`, `app_inventory.py`.
- **Desktop (`studio/desktop/`)**: `watcher_lock.py` (`fcntl.flock` single-instance lock + crash-safe `WatcherPauseController`).
- **Startup & Services (`studio/startup/`)**: `xdg_autostart.py`, `systemd_user.py`, `process_metrics.py`, `journal_reader.py`, `diagnostics.py`.
- **Profiles (`studio/profiles/`)**: `models.py`, `schema.py`, `archive.py` (`.zdsprofile` ZIP+JSON), `store.py`, `collector.py`, `compatibility.py`, `diff.py`, `rollback.py`, `restore.py`, and 8 isolated category providers under `studio/profiles/providers/`.
- **UI (`studio/ui/`)**: `navigation.py`, `theme_bridge.py`, and page controllers under `studio/ui/pages/` (`startup_page.py`, `services_page.py`, `diagnostics_page.py`, `profiles_page.py`, `history_page.py`).
