# Zorin Desktop Studio

A Python and GTK3 desktop & system management center for Zorin OS and GNOME-based Linux distributions.

[Türkçe Dokümantasyon](README.tr.md)

## Features (v3.0.0)

- **Desktop Icons, Launchers & Layouts:** Manage desktop icons, `.desktop` shortcuts, and saved workspace icon layouts.
- **GNOME Extensions Manager (`studio/extensions`):** Inspect user/system extensions, check GNOME Shell compatibility, detect overlapping dock/inhibit conflicts, and safely install/remove user extensions.
- **System & Hardware Information (`studio/system_info`):** Read-only overview of distro, kernel, CPU, RAM/swap/zram, GPU (with safe `nvidia-smi` fallback), storage mounts, battery health, and anonymized Text/JSON/Markdown report export.
- **Advanced Desktop Settings (`studio/desktop_settings`):** Capability-gated GSettings controls with schema/key/type/range/writability checks and shortcut conflict detection.
- **Power Management (`studio/power`):** Hibernation readiness diagnostics (`CanHibernate`, swap, resume, Secure Boot, NVIDIA), Polkit rule management, reversible GRUB/initramfs backups, power profiles (`power-profiles-daemon` / TLP conflict guard), and sleep/idle timers.
- **Workspace Profiles (`studio/profiles`):** Portable `.zdsprofile` export/import with compatibility checks, diff preview, extension state restore, pre-apply rollback snapshots, and crash recovery.
- **Flatpak Permissions (`studio/permissions`):** Inspect manifest vs `--user` overrides, highlight risky permissions, and preview/apply/reset user overrides.
- **System Maintenance (`studio/maintenance`):** Factual health checks and user-confirmed cleanup of Desktop Studio caches and stale rollback snapshots.
- **SourceDock Integration (`studio/core/integration.py`):** Versioned CLI/JSON contract (`contract_version: 2`, `docs/INTEGRATION.md`) preserving full independence.

## Running Tests & Packaging

```bash
python3 -m compileall -q main.py ui.py studio tests
xvfb-run -a env PYTHONPATH=. pytest -v tests/
bash build_deb.sh
```

## License

MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
