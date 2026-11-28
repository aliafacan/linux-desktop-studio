# Changelog

## 3.0.0 (2026-11-29)

- **Zorin UI Kit Shell**: Adopted `zorin-ui-kit` (`brand="desktop-studio"`) with `HeaderBar`, collapsible left navigation, `system`/`dark`/`light` themes, and `90%`–`125%` scaling.
- **Icon Backend Isolation**: App launches normally with all other modules active when no supported desktop-icons extension is detected.
- **Applications & XDG Autostart (Phase 2)**: Read-only multi-source app inventory, `schema: 1` JSON export, SourceDock CLI handoff, and full user/system-override XDG autostart manager with duplicate/broken detection.
- **Background Services, Process Metrics, Logs & Diagnostics (Phase 3)**: User systemd service/timer management (system units & critical GNOME services protected), `/proc` interval CPU%/RAM tracking, `journalctl --user` redacted viewer, unified diagnostics, and action history.
- **Workspace Profiles (Phase 4)**: `.zdsprofile` ZIP+JSON backup/import/diff/compatibility/rollback with `flock` concurrency lock and `WatcherPauseController` coordination.
- **Packaging & CI (Phase 5)**: Bundled MIT `zorin_ui` (`core` + `gtk3` + `_tokens`) in `build_deb.sh`, added `.github/workflows/ci.yml`, and added `--page` / `--integration-capabilities` CLI flags.

## 2.1.0

- Added `DesktopWatcher` background layout auto-restore.
