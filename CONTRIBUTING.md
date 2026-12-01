# Contributing to Zorin Desktop Studio

Thank you for your interest in contributing to Zorin Desktop Studio!

## Development Setup

```bash
# Run syntax check
python3 -m compileall -q main.py ui.py studio tests

# Run full test suite under Xvfb
xvfb-run -a env PYTHONPATH=. pytest -v tests/

# Build Debian package
bash build_deb.sh
```

## Architecture & Boundaries

- **License:** Zorin Desktop Studio is MIT-licensed. Never copy GPL-3.0 code (such as SourceDock) into this repository; integrate strictly via the versioned CLI/JSON contract in `docs/INTEGRATION.md`.
- **Safe Subprocess Execution:** Always use `studio.core.commands.run_command` with explicit argument lists (`shell=False`).
- **GSettings Safety:** Use `studio.desktop_settings.DesktopSettingsService` so schema, key, type, range, and writability are verified before every write.
- **Privileged Operations:** All `pkexec` actions require explicit user confirmation, strict path allowlists, and reversible backups.
- **i18n:** Keep `TRANSLATIONS["tr"]` and `TRANSLATIONS["en"]` in `i18n.py` in sync (`tests/test_i18n_completeness.py`).
