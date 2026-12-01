# UI/UX page pass

The owned Desktop Studio pages already use the v3 patterns from the redesign
brief: page headers with wrapped actions, compact list rows, master/detail
split views for editable inventories, symbolic status badges, and scrollable
technical sections. Existing controllers, navigation keys, confirmation flows,
and SourceDock/Flatpak/systemd hand-offs were retained.

## Reviewed destinations

- Desktop: Icon Settings, Shortcuts, Layouts, and GNOME Extensions
- System: Applications, Flatpak Permissions, Startup Applications, Services,
  Power Management, Maintenance, and Diagnostics & Logs
- Workspace: Profiles

The pages keep advanced or technical information close to the selected item,
while list-level actions remain visible and safe actions retain their existing
confirmation and capability checks. Empty states are localized and actionable.

## Follow-up / verification

The services page had toolbar strings created only in Turkish, which meant a
language switch could leave a mixed-language page. Its initial construction and
`refresh_texts()` path now localize the header, scope controls, status filter,
search placeholder, and refresh action; rebuilding the status combo preserves
the active filter key.

Additional structural pass:

- `studio/ui/pages/power_page.py` now keeps Swap/GRUB/initramfs and rollback
  controls inside a collapsed Advanced Configuration expander; readiness and
  capability labels remain localized and actions are unchanged.
- `studio/ui/pages/permissions_page.py` keeps the editable `--user` override
  editor visible while collapsing verbose manifest filesystem/socket/device
  details behind a Manifest Permissions expander.
- `studio/ui/pages/icon_settings_page.py` and `layouts_page.py` use the shared
  semantic section/settings primitives so grouped controls inherit final shell
  spacing and accessible focus styling.

The remaining inventory pages already had list/detail or tab structures and
were left behaviorally intact: Extensions keeps compatibility and scope badges
next to installed rows; Applications and Permissions separate source/override
actions; Maintenance and Diagnostics keep health results and journal access;
Profiles keeps list-level create/import and selected-profile actions. No
controller or CLI operation was removed.

Follow-up implementation:

- `extensions_page.py`: installed rows now foreground name, description, scope/
  compatibility badges, and the enable switch. UUID/version and preferences,
  folder, and user-removal actions are grouped under a collapsed Technical
  details expander. Discover and Compatibility tabs remain intact.
- `maintenance_page.py`: health and cleanup sections now use shared settings
  group/section primitives while retaining separate confirmation-gated cleanup.
- `diagnostics_page.py`: diagnostic rows retain localized remediation and
  navigation actions with raw source/detail text behind Technical Details.
- `profiles_page.py`: selected-profile details remain separate from the compact
  list-level create/import/action bar; no destructive or compatibility flow was
  changed.

Targeted verification: 7 GTK UI tests passed (`test_ui_pages_functional.py` and
`test_faz6_3_pages.py`).

Run the repository's GTK verification with the project runtime:

```text
xvfb-run -a env PYTHONPATH=.:vendor GSETTINGS_BACKEND=memory \
  /tmp/zds-redesign-verify/bin/python -m pytest -q tests/test_ui_pages_functional.py tests/test_faz6_2_three_pages.py tests/test_faz6_3_pages.py
```
