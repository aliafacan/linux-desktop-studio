# Security Policy

## Supported Versions

Only the latest `v3.x` development/release line is actively maintained with security updates.

## Security Model & Boundaries

- **No `shell=True`**: All subprocess invocations use explicit argument lists via `studio/core/commands.py`.
- **Privileged Actions (`pkexec`)**: GRUB/initramfs and Polkit changes require explicit user confirmation, enforce strict target allowlists (`ALLOWED_SYSTEM_TARGETS`), validate backup paths inside `PowerBackupStore`, and automatically attempt rollback on partial apply failure.
- **Archive Safety**: `.zdsprofile` and GNOME extension `.zip` archives enforce path-traversal checks, symlink rejection, member count limits, uncompressed size caps, compression ratio limits, duplicate-entry rejection, and UUID/schema validation.
- **User-Scope Defaults**: Flatpak permission overrides default to `--user` and require explicit confirmation for risky permissions (`host`, `x11`, `device=all`).

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories or by contacting the repository maintainer before public disclosure.
