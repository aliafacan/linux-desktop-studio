# Production Hardening Report

## Scope

This release hardens the lock-screen theme writer and the managed lock-power
extension without shadowing or modifying an existing system extension UUID.

## Security decisions

- Theme writes are limited to detected GNOME mode JSON files and discovered
  `gnome-shell-theme.gresource` resources.
- Production writes use the packaged fixed-scope root helper through `pkexec`;
  arbitrary paths and arbitrary backup restores are rejected.
- Writes are serialized with `flock`, staged atomically, and preserve unrelated
  JSON fields. The original and applied digests are recorded in a versioned
  transaction state file.
- Unsupported distributions, unknown GNOME versions, missing helpers, and
  system-extension UUID conflicts remain read-only.
- The extension uses asynchronous logind D-Bus calls, re-checks capabilities at
  activation time, and removes only its own menu items.

## Verification

The repository test suite passes with GTK under Xvfb (147 tests). The managed extension also
passes Node syntax validation and the Debian package build includes the helper
with executable permissions.

The second audit additionally checks root ownership and non-writable directory
chains in the helper, rejects symlinks and mode-file replacement races, and
validates malformed configuration/state inputs. A reproducible first-visible-
window benchmark was not obtained in the headless environment because the GTK
window did not expose a stable X11 title to the polling probe; no timing claim
is made here.

## Known boundary

Flatpak cannot safely write host `/usr/share/gnome-shell` mode files from the
sandbox. The UI therefore reports theme controls as read-only there; a native
`.deb` installation is required for that integration.
