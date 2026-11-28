# SourceDock Integration Contract (v1)

Both applications expose `--integration-capabilities` returning machine-readable JSON (`contract_version: 1`) and operate independently when the other is absent.

## CLI Surface

- **Desktop Studio (`zorin-icon-settings`)**:
  - `--page <overview|icon_settings|launchers|layouts|applications|startup|services|diagnostics|profiles|history|help>`
  - `--integration-capabilities`
  - `--restore-startup-layout` (preserved)
  - `--watch-desktop` (preserved)
- **SourceDock (`sourcedock`)**:
  - `--export-inventory` (stdout `schema: 1` JSON)
  - `--restore-app-list <FILE>` (passive preview via `plan_restore`, max 1 MiB)
  - `--integration-capabilities`
  - `--details <DESKTOP_ID>`, `--uninstall <DESKTOP_ID>`, `--updates` (preserved)

## License Boundary

Zorin Desktop Studio is **MIT** licensed; SourceDock is **GNU GPL v3**. Integration uses CLI invocation and `schema: 1` JSON interchange only — zero GPL-3.0 code is copied into Desktop Studio.
