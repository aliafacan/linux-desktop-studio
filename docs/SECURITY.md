# Security Model

- **Least Privilege**: All new modules (XDG autostart, systemd user units, process metrics, journal reader, workspace profiles, action history) operate strictly in user space without `sudo`, `pkexec`, or root access. Privileged operations remain isolated in `backend.py` for Zorin Desktop Icons `enums.js` / `glib-compile-schemas`.
- **Atomic I/O & Symlink Defense**: `studio/core/atomic_io.py` writes via sibling temporary files + `flush()` + `os.fsync()` + `replace()`, refusing symbolic links.
- **Archive Safety (`.zdsprofile`)**: `studio/profiles/archive.py` enforces member count (`64`), member size (`8 MiB`), total size (`32 MiB`), compression ratio (`100`), rejects `..`, absolute paths, symlinks/hardlinks/special files, and verifies SHA-256 `checksums.json` (integrity check only, not a trusted origin signature).
- **Passive Import & Risky Approval**: Importing `.zdsprofile` never modifies settings or executes commands. Custom shortcut commands, XDG `Exec=` changes, extension toggles, and service `enable`/`disable` require explicit user confirmation.
- **Secret Exclusion & Redaction**: `studio/profiles/schema.py` and `studio/core/redaction.py` strip/mask passwords, tokens, API keys, SSH, Wi-Fi, and VPN credentials.
- **Watcher Coordination**: `WatcherInstanceLock` (`flock`) prevents duplicate watchers; `WatcherPauseController` uses PID+TTL checks so crashes never cause permanent pauses.
- **Write-Ahead Profile Rollback**: `ProfileRestoreService` captures previous GSettings, tool configs, and extension states and persists the snapshot + `.pending_restore.json` before mutating host state; recovery runs under `_ProfileApplyLock`.
- **GNOME Extension Install Safety**: `studio/extensions/manager.py` enforces per-UUID `flock`, HTTPS-only trusted-host redirects, 1 MiB metadata / 10 MiB zip / 25 MiB extracted / 500 member / 50x ratio limits, UUID & GNOME Shell version checks, and atomic staging swap with automatic backup restoration.
- **Power RC Guard**: Privileged GRUB/initramfs writes (`studio/power/advanced_config.py`) are disabled in the v3.0.0-rc release (`PRIVILEGED_GRUB_WRITE_ENABLED = False`) pending root-owned backup storage.
