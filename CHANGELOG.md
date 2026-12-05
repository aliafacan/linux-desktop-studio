# Changelog

## Next

- Add the Lock Screen page under Desktop Layout with dynamic GNOME theme-resource selection, atomic backup/restore, unsupported-mode safeguards, and package-update reversion detection.
- Add the bundled MIT-managed `lock-power@aliafacan.dev` extension with independent hibernate/restart/power-off toggles, logind capability gating, and idempotent user-scope installation.
- Move Lock Screen controls into Settings, hide the redundant Applications destination while preserving legacy deep links, and refresh settings labels consistently after language changes.
- Resolve system-theme previews consistently for icon and layout previews.
- Harden lock-screen writes with a fixed-scope privileged helper, serialized
  transactions, verified state, package-update preservation, and explicit
  confirmation dialogs.
- Make lock-power D-Bus capability checks asynchronous and repeatable, and
  defer application inventory and lock-screen discovery until their pages are
  opened.
- Harden the privileged helper's root ownership, directory-chain, symlink, and
  replacement checks; expand regression tests and CI/package validation.
- Rename the visible product to Desktop Studio while preserving the historical
  package, launcher, config, Flatpak, extension, profile, and integration IDs;
  add a capability matrix and repository-rename preparation guide.

## 3.0.0-rc (2026-12-01)

- **Disk Health Center**: Physical drive SMART/NVMe monitoring, local measurement history, confirmed UDisks self-tests, and privacy-masked reports.

- **Zorin UI Kit Shell & Vendoring**: Vendored MIT `zorin_ui` (`core`, `gtk3`, `_tokens`) into `vendor/zorin_ui/` for deterministic `.deb` and CI builds; collapsible sidebar navigation and `90%`–`125%` scaling.
- **New Core & System Modules (with GTK3 UI)**:
  - **GNOME Extensions (`studio/extensions/`, `extensions_page.py`)**: Installed user/system management, compatibility & conflict warnings, atomic staging install with per-UUID lock and HTTPS redirect validation.
  - **System & Hardware Info (`studio/system_info/`, `system_information_page.py`)**: Read-only hardware overview and anonymized Text/Markdown/JSON report export.
  - **Advanced Desktop Settings (`studio/desktop_settings/`, `desktop_settings_page.py`)**: Capability-gated GSettings controls with pre/post validation and revert.
  - **Flatpak App Permissions (`studio/permissions/`, `permissions_page.py`)**: Manifest vs `--user` override management and `--app-id` deep-linking.
  - **System Maintenance (`studio/maintenance/`, `maintenance_page.py`)**: Factual health checks and confirmation-gated cache cleanup.
  - **Power Management (`studio/power/`, `power_page.py`)**: Power profiles (`power-profiles-daemon` / TLP guard), sleep timers, and 5-state hibernation readiness diagnostics *(privileged GRUB/initramfs writes disabled in RC)*.
- **Workspace Profiles & Recovery**: Write-ahead rollback snapshots, `.pending_restore.json` crash recovery under `flock`, and GNOME extension state restore.
- **SourceDock Integration (`contract_version: 2`)**: Versioned CLI/JSON contract (`--page`, `--app-id`, `--integration-capabilities`) with 1 MiB / schema-1 JSON validation.

## 2.1.0

- Added `DesktopWatcher` background layout auto-restore.
