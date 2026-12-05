# Lock Screen integration

Desktop Studio edits only a detected GNOME mode JSON file that contains a
`themeResourceName` string. Theme resources are discovered below the installed
GNOME Shell directories; no Zorin theme name or resource path is hard-coded.

Before the first change, the original mode file is copied to the user's
Desktop Studio data directory and a versioned transaction state records its
digests. Restore changes only `themeResourceName` in the current file, so newer
package fields are preserved; arbitrary backup paths are never read. If
the current value differs from the last applied value, the UI reports that a
package update may have reverted the setting. Unsupported distributions or
GNOME modes are read-only.

The lock-screen power menu is a separate user extension with UUID
`lock-power@aliafacan.dev`. It is never installed over a system extension with
the same UUID. The extension reads a user configuration file, adds only the
enabled logind actions while `Main.sessionMode.isLocked` is true, and removes
all of its own items on unlock or disable. `CanHibernate`, `CanReboot`, and
`CanPowerOff` are queried without changing Polkit policy; denied actions stay
disabled. Existing Suspend remains untouched.

Production theme writes go through the packaged fixed-scope root helper via
`pkexec`. The helper serializes operations with a root-owned `/run/lock` lock
and stores trusted transaction metadata under `/var/lib/zorin-icon-settings`;
user-owned state is never trusted for privileged restore. Missing helpers leave
the controls read-only. The actions can still
discard unsaved work. Desktop Studio does not weaken Polkit rules or override
logind inhibitors. A sign-out/sign-in may be required after changing the GNOME
Shell theme resource.
