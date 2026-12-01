# SourceDock Integration Contract (v2)

Both applications expose `--integration-capabilities` returning machine-readable JSON (`contract_version: 2`, backward-compatible with v1) and operate independently when the other is absent.

## CLI Surface

- **Desktop Studio (`zorin-icon-settings`)**:
  - `--page <overview|icon_settings|launchers|layouts|applications|startup|services|power|extensions|system-information|desktop-settings|permissions|maintenance|diagnostics|profiles|history|help>`
  - `--app-id <APP_OR_FLATPAK_ID>` (optional deep-link target for permissions/startup)
  - `--integration-capabilities`
  - `--restore-startup-layout` (preserved)
  - `--watch-desktop` (preserved)
- **SourceDock (`sourcedock`)**:
  - `--export-inventory` (stdout `schema: 1` JSON)
  - `--restore-app-list <FILE>` (passive preview via `plan_restore`, max 1 MiB)
  - `--integration-capabilities`
  - `--details <DESKTOP_ID>`, `--uninstall <DESKTOP_ID>`, `--updates` (preserved)

## License Boundary

Zorin Desktop Studio is **MIT** licensed; SourceDock is **GNU GPL v3**. Integration uses CLI invocation and `schema: 1` JSON interchange only (validated <= 1 MiB) — zero GPL-3.0 code is copied into Desktop Studio.
