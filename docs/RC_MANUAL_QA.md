# RC Manual QA

## Zorin OS 18.1 / GNOME 46

1. Open **Settings → Lock Screen** and verify the detected distribution,
   GNOME version, and discovered resources.
2. Select a theme, accept the warning, sign out/in, and verify the lock-screen
   quick-settings appearance. Confirm that unrelated mode JSON fields remain.
3. Select **Restore default** and verify the original resource returns.
4. Enable each power action independently. Lock the session and confirm only
   logind-allowed actions appear; existing Suspend remains.
5. Repeat lock/unlock and open/close quick settings several times. Confirm no
   duplicate entries or stale entries remain.
6. Disable and remove the managed extension. Confirm the original menu returns.
7. Cancel theme and preference reset confirmations and verify no state changes.

## Safety checks

- Do not test power actions by activating them. Inspect availability only.
- Verify a system extension with the same UUID is reported as a conflict and is
  never copied over.
- Verify the Flatpak build reports host theme writes as read-only.
- Record startup, Settings, Lock Screen, and Applications page timings on a
  real GNOME 46 desktop; headless timing is intentionally not treated as a
  release measurement.
