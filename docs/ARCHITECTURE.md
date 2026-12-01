# Architecture

Zorin Desktop Studio v3.0.0-rc is a modular Python 3.10+ / GTK3 desktop and system management suite built on vendored **Zorin UI Kit** (`brand="desktop-studio"`, MIT):

- **Entrypoints**: `main.py` (`--restore-startup-layout`, `--watch-desktop`, `--page <key>`, `--app-id <id>`, `--integration-capabilities`) and `zorin-icon-settings.py`.
- **Legacy Shims**: `layout_store.py`, `autostart.py`, `desktop_layouts.py`, `desktop_entries.py`, `preferences.py`, `backend.py`, `desktop_watcher.py` preserve existing contracts and file formats.
- **Core (`studio/core/`)**: `commands.py` (safe `shell=False` runner), `capabilities.py` (60s TTL capability snapshot), `integration.py` (SourceDock CLI/JSON `contract_version: 2`), `atomic_io.py`, `redaction.py`, `history.py`, `app_inventory.py`.
- **Desktop (`studio/desktop/`)**: `watcher_lock.py` (`fcntl.flock` single-instance lock + crash-safe `WatcherPauseController`).
- **Desktop Settings (`studio/desktop_settings/`)**: Capability-gated GSettings wrapper with schema/key/type/range/writability checks and shortcut conflict detection.
- **GNOME Extensions (`studio/extensions/`)**: User/system extension discovery, shell compatibility, conflict detection, atomic staging install with per-UUID lock, HTTPS redirect validation, and download/metadata caps.
- **System Info (`studio/system_info/`)**: Read-only OS/CPU/RAM/GPU/storage/battery collector and anonymized Text/Markdown/JSON report exporter.
- **Power (`studio/power/`)**: Hibernation readiness diagnostics, Polkit rule builder, power profiles (`power-profiles-daemon` / TLP conflict guard), sleep timers, and RC-disabled GRUB/initramfs writers.
- **Flatpak Permissions (`studio/permissions/`)**: Manifest vs `--user` override inspector, risky permission warnings, and `--user`-scoped override manager.
- **Maintenance (`studio/maintenance/`)**: Factual health checks and confirmation-gated cache/rollback cleanup.
- **Startup & Services (`studio/startup/`)**: `xdg_autostart.py`, `systemd_user.py`, `process_metrics.py`, `journal_reader.py`, `diagnostics.py`.
- **Profiles (`studio/profiles/`)**: `.zdsprofile` ZIP+JSON backup/import/diff/compatibility/write-ahead rollback/crash recovery and 9 category providers under `studio/profiles/providers/`.
- **UI (`studio/ui/`)**: `navigation.py`, `theme_bridge.py`, `components.py`, and page controllers under `studio/ui/pages/`.
