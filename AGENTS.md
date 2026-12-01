# AGENTS.md — Zorin Desktop Studio

Guidance for AI coding agents and contributors working on this repository.

## Project Scope

- **Zorin Desktop Studio** (`zorin-icon-settings`) is a **Python + GTK3** desktop and system management center licensed under **MIT**.
- Do **not** rewrite the UI in GTK4/libadwaita or build a custom GNOME Shell/taskbar/start menu.
- Do **not** copy GPL-3.0 code from `SourceDock` into this repository. Integrate strictly via the versioned CLI/JSON contract in [docs/INTEGRATION.md](docs/INTEGRATION.md).

## Key Directories

- `main.py`, `ui.py`, `i18n.py`: Entry point, main window shell, TR/EN translations.
- `studio/core/`: Safe subprocess runner (`commands.py`), capability detection (`capabilities.py`), redaction, history, atomic I/O, and SourceDock integration (`integration.py`).
- `studio/extensions/`: GNOME Shell extension discovery, lifecycle, zip validation, and conflict rules.
- `studio/system_info/`: Read-only hardware/OS collector and anonymized report exporter.
- `studio/desktop_settings/`: Capability-gated GSettings wrapper with pre/post validation.
- `studio/power/`: Hibernation readiness, Polkit rule manager, reversible GRUB/initramfs backups, power profiles, and sleep timers.
- `studio/permissions/`: Flatpak permission inspector and `--user`-scoped override manager.
- `studio/maintenance/`: Factual health checks and confirmation-gated cache cleanup.
- `studio/profiles/`: `.zdsprofile` export/import, diff, pre-apply rollback, and crash recovery.
- `vendor/zorin_ui/`: Vendored MIT `zorin-ui-kit` (`core`, `gtk3`, `_tokens`) for deterministic builds.

## Verification Commands

```bash
python3 -m compileall -q main.py ui.py studio tests
xvfb-run -a env PYTHONPATH=. pytest -v tests/
bash build_deb.sh
```
