# Security Model

- **Least Privilege**: All new modules (XDG autostart, systemd user units, process metrics, journal reader, workspace profiles, action history) operate strictly in user space without `sudo`, `pkexec`, or root access. Privileged operations remain isolated in `backend.py` for Zorin Desktop Icons `enums.js` / `glib-compile-schemas`.
- **Atomic I/O & Symlink Defense**: `studio/core/atomic_io.py` writes via sibling temporary files + `flush()` + `os.fsync()` + `replace()`, refusing symbolic links.
- **Archive Safety (`.zdsprofile`)**: `studio/profiles/archive.py` enforces member count (`64`), member size (`8 MiB`), total size (`32 MiB`), compression ratio (`100`), rejects `..`, absolute paths, symlinks/hardlinks/special files, and verifies SHA-256 `checksums.json` (integrity check only, not a trusted origin signature).
- **Passive Import & Risky Approval**: Importing `.zdsprofile` never modifies settings or executes commands. Custom shortcut commands, XDG `Exec=` changes, extension toggles, and service `enable`/`disable` require explicit user confirmation.
- **Secret Exclusion & Redaction**: `studio/profiles/schema.py` and `studio/core/redaction.py` strip/mask passwords, tokens, API keys, SSH, Wi-Fi, and VPN credentials.
- **Watcher Coordination**: `WatcherInstanceLock` (`flock`) prevents duplicate watchers; `WatcherPauseController` uses PID+TTL checks so crashes never cause permanent pauses.
