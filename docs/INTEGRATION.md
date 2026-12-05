# SourceDock Integration Contract (v2)

Both applications expose `--integration-capabilities` returning machine-readable JSON (`contract_version: 2`, backward-compatible with v1) and operate independently when the other is absent.

Desktop Studio owns desktop/system settings and diagnostics. SourceDock owns
package installation, removal, and update workflows; this repository does not
copy SourceDock code or depend on its private modules.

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

### SourceDock window request acknowledgement

SourceDock's optional `request-ack-v1` capability uses the existing GUI
arguments. A compatible receiver writes `SOURCEDOCK_REQUEST_ACCEPTED/1` on a
separate standard output line. The token means the receiver has accepted the
route. An application lookup, restore preview or package operation can
still fail after acknowledgement. SourceDock presents such results in its own
window.

The optional `single-instance` capability routes those requests through the
desktop application's session-bus instance. Desktop Studio calls the same CLI
on older builds. In that case its feedback reports process startup without a
window confirmation. It validates the argument, coalesces identical in-flight
requests and watches for an early exit. Executable discovery and acknowledgement
waiting run outside GTK.
