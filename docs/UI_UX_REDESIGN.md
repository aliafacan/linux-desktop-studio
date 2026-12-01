# Desktop Studio v3 UI/UX redesign

The baseline is commit `b09b4e4` on `feat/v3-production-readiness`.
Baseline captures are in `artifacts/ui-redesign/before/`. They use a
temporary home directory, in-memory GSettings and a GTK3 virtual display.

## Baseline audit

- Overview gives six counters equal weight and repeats their destinations in
  the quick links. The optional icon backend warning displaces core content.
- System Information repeats summary values in separate bordered cards and
  rows. Hardware fields are easier to compare in aligned columns.
- Desktop Settings shows schema and key identifiers under ordinary controls.
  Appearance, input and workspace controls need predictable grouping.
- Icon Settings needs a clear relationship between the active preview,
  unapplied changes and the apply/reset actions.
- Shortcuts shows two empty panes when the desktop is empty. Search, selection
  and editing need a recognizable list/detail hierarchy.
- Layouts gives the empty list and startup preferences disproportionate
  vertical space, and uses a separate sidebar entry from the icon workspace.
- Extensions exposes UUIDs and repeated actions in the installed list. Separate
  discovery from installed management and keep compatibility information reachable.
- Applications presents several toolbar actions at equal weight. Its inventory
  and Flatpak Permissions should share a destination.
- Startup shows summary cards and multiple filters above the list. Preserve
  actionable problem states and the distinction between editable user entries
  and system entries.
- Services shows runtime and enablement alongside technical identifiers.
  Keep the failed filter visible and put process, journal and unit information
  near the selected service.
- Flatpak Permissions allocates a large empty detail pane. Keep source and
  override information distinct and place actions near their permission groups.
- Power needs everyday power and sleep controls before hibernation internals.
- Maintenance and Diagnostics each show health-related information. Give these
  a shared destination and keep the journal reachable.
- Profiles needs create and import at list level, with compatibility,
  comparison and rollback alongside the selected profile.
- History needs localized action/status text and selected-operation details.
- Help and preferences should be easy to find even when the sidebar scrolls.

## Information architecture

- General — Overview, System Information.
- Desktop — Desktop Settings, Desktop Layout (Icons, Shortcuts, Layouts),
  GNOME Extensions.
- System — Applications (Installed, Flatpak Permissions), Startup & Services
  (Startup Applications, Services), Power Management, Maintenance & Diagnostics
  (System Health, Diagnostics & Logs).
- Workspace — Profiles, Action History.
- Application — Settings dialog and Help & About.

The shell owns the destination and tab mapping. Existing page keys remain
valid in navigation and on the CLI. Existing controllers keep their instances
and state when moving between destinations or changing the app language.

## Shared layout

Use SourceDock's compact toolbar, readable list density and subdued navigation
selection as references. Use the existing MIT Zorin UI Kit semantic colors and
spacing tokens. Desktop Studio groups tasks by system area and owns its own
shell and view hierarchy. Use symbolic icons, an approximately 240 px sidebar
with compact mode, a single content inset, and an active style with both
background and text weight. Use native focus and accessible names. Use heading
and description hierarchy, compact grouped settings, list/detail views and
expandable technical details. Buttons keep their existing confirmation and
capability checks. Keep long sections vertically scrollable and let toolbars
wrap before increasing the window minimum.

## Implementation and independent review

The UI agent refit installed extensions, icon and layout sections, Flatpak
manifest details, power configuration, service controls, and profile details.
The localization agent added paired navigation and status strings, localized
History and Services, and extended the GTK and translation tests. Both used
GPT-5.6 Luna with Medium reasoning.

The coordinator implemented the shell and GTK3 reference pages, then reviewed
both agents' diffs and compared rendered windows against the baseline. The
review found oversized summary cards, excessively tall extension switches,
narrow-page overflow, and English status settings that still rendered Turkish
service state labels. Follow-up changes made grouped toolbars compact, removed
horizontal overflow at the tested sizes, used semantic theme colors for
feedback, and localized the service states and diagnostics controls. The
review also fixed a draft-loss path in the launcher editor and verified that
the permissions deep-link loads its selected application's snapshot.

The new Overview uses operating system and session information, one-minute CPU
load, RAM use, and relevant alerts. System Information shares the same compact
label/value rows. Desktop Settings uses labeled controls and a technical-free
default view. The inventory, permission, startup, service and profile pages
keep actions near the selected item. Safety confirmations and the versioned
CLI/JSON handoffs remain in the existing execution paths.

## Verification

- Python compilation succeeded. The full suite passed all 94 tests with two
  warnings from the existing duplicate-member archive fixtures.
- The Debian package
  [zorin-icon-settings_3.0.0_all.deb](../dist/zorin-icon-settings_3.0.0_all.deb)
  built successfully. Its extracted launcher returned integration contract
  version 2 with all legacy page keys. The package was verified by extraction.
- The [before and after comparison](../artifacts/ui-redesign/before-after.png)
  shows Overview, Desktop Settings, Applications and Power. The
  [baseline captures](../artifacts/ui-redesign/before/) use commit `b09b4e4`.
- Each 1366×768 [English light](../artifacts/ui-redesign/after/en-light/),
  [English dark](../artifacts/ui-redesign/after/en-dark/),
  [Turkish light](../artifacts/ui-redesign/after/tr-light/) and
  [Turkish dark](../artifacts/ui-redesign/after/tr-dark/) set contains 21
  distinct GTK captures. They cover 17 legacy pages, extension discovery and
  compatibility, the journal tab, and the Settings dialog.
- [Responsive captures](../artifacts/ui-redesign/responsive/) exercise
  640×480 at 125%, 1024×600 at 125%, 1280×720 at 90%, 1366×768 at 100%, and
  1920×1080 at 110%. Geometry logs record the mapped page and outer scrolling
  range. Contact sheets are in [sheets](../artifacts/ui-redesign/sheets/).
- [Verification logs](../artifacts/ui-redesign/logs/) include the suite,
  package build and extracted CLI contract. Captures ran on isolated X11
  displays with sandboxed preferences, sample inventory data, and in-memory
  GSettings. A supplemental minimum-size capture renders the icon controls
  with a fixture backend.

## Pending acceptance

Review the comparison and exercise the live GNOME icon apply and revert flow,
user-systemd actions, and SourceDock handoff in a normal Zorin session. The
isolated display exercises supported and unavailable views using a mix of
read-only host information and fixtures. It leaves privileged operations,
real compositor and screen-reader behavior, and final product acceptance for
manual review. Some backend diagnostics and third-party descriptions retain
their source text. The checks cover both languages of the normal page views,
navigation, and tested status and dialog paths.
