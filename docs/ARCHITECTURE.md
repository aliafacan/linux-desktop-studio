# Architecture

Desktop Studio v3.0.0-rc is an independent modular Python 3.10+ / GTK3 Linux desktop and system management suite, first developed for Zorin OS and built on vendored **Zorin UI Kit** (`brand="desktop-studio"`, MIT):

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
- **Lock Screen (`studio/lock_screen/`)**: Dynamic GNOME mode/resource discovery, versioned user transaction state, serialized atomic updates, and a fixed-scope packaged helper for the only supported privileged write. Flatpak and unsupported sessions remain read-only.
- **Capability boundary**: `studio/core/capabilities.py` detects binaries, session type, D-Bus/systemd, GNOME Shell, Flatpak, Polkit, SMART, NVMe, and SourceDock. GNOME-specific services are not selected on non-GNOME desktops; Zorin-specific desktop-icon adapters remain isolated in the legacy backend.

### Storage health

`studio/storage_health` separates physical inventory, telemetry normalization,
UDisks operations, local history and exports. `lsblk` inventory preserves
physical-to-mapped-volume relationships while excluding kernel virtual devices.
WWN or model and serial form a hashed persistent identity. Devices without
either are kept in the current session.

SMART exit flags remain separate from process timeouts and permission errors.
NVMe standard data units use 512,000 bytes per unit and comparisons use exact
integer counters. ATA vendor-specific lifetime and I/O fields stay raw unless
their semantics are known. See the
[NVM Express Base Specification](https://www.nvmexpress.org/wp-content/uploads/NVM-Express-Base-Specification-2.0c-2022.10.04-Ratified.pdf)
and [smartmontools source](https://github.com/smartmontools/smartmontools).

GTK performs device I/O in a worker. Overview, Maintenance and Diagnostics
consume the shared cached results. History is bounded, locked and atomically
replaced with user-only permissions. Self-test operations are allowlisted and
revalidate hardware before dispatching to the
[UDisks ATA](https://storaged.org/udisks/docs/gdbus-org.freedesktop.UDisks2.Drive.Ata.html)
or [UDisks NVMe](https://storaged.org/udisks/docs/gdbus-org.freedesktop.UDisks2.NVMe.Controller.html)
interface.
