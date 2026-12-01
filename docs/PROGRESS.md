# Zorin Desktop Studio v3.0.0 — Progress Tracker

- **Branch:** `feat/v3-production-readiness`
- **Base Commit:** `2c63632` (`feat/extension-faz0-1`)
- **Test Runner:** `xvfb-run -a env PYTHONPATH=. /home/ali/Desktop/projeler/zorin/zorin-ui-kit/.venv/bin/pytest -v tests/`

## Completed Phases

### Faz 0 — Technical Audit & Branch Setup
- [x] Created `feat/v3-production-readiness` from `feat/extension-faz0-1`
- [x] Verified baseline (`50/50` pytest passing)
- [x] Inspected `build_deb.sh`, `.github/workflows/ci.yml`, Flatpak manifest, `studio/profiles/restore.py`, `studio/profiles/archive.py`, `studio/power/advanced_config.py`, `studio/power/extension_manager.py`, `main.py`
- [x] Documented P0–P3 findings in `docs/TECHNICAL_AUDIT.md`

### Faz 1 — Core Architecture (`commands.py` & `capabilities.py`)
- [x] Created `studio/core/commands.py` (`CommandResult`, `which_binary`, `run_command` with timeout, `shell=False`, and `redact_sensitive_text`)
- [x] Created `studio/core/capabilities.py` (`SystemCapabilities`, `detect_capabilities` with 60s TTL cache)
- [x] Verified `tests/test_core_commands_capabilities.py` (6/6 passed)

### Faz 2 — Deterministic UI Kit Packaging
- [x] Vendored `zorin_ui` (`v0.4.1-1-g94e543b`: `core`, `gtk3`, `_tokens`, `LICENSE`, `VENDORED_FROM.txt`) into `vendor/zorin_ui/`
- [x] Added `vendor/` `sys.path` fallback in `main.py` and `tests/conftest.py`
- [x] Updated `build_deb.sh` to bundle `vendor/zorin_ui` and fail if missing; updated Flatpak manifest
- [x] Verified `bash build_deb.sh` + `dpkg-deb -c` + `56/56` pytest passing

### Faz 3 — P0 Security Hardening
- [x] `studio/power/advanced_config.py`: strict `ALLOWED_SYSTEM_TARGETS` allowlist, backup store containment check, auto-rollback on partial `apply_grub_and_initramfs` failure
- [x] `studio/power/extension_manager.py`: UUID & shell-version check, zip size/member/extracted/ratio/duplicate limits, streaming download cap
- [x] `studio/profiles/restore.py` & `rollback.py`: pre-apply persistent snapshot, incremental updates, `.pending_restore.json` crash-recovery marker + `detect_incomplete_restore` / `recover_incomplete_restore`
- [x] Verified `tests/test_security_hardening.py` + full suite (`60/60` pytest passing)

### Faz 4 — General GNOME Extensions Manager
- [x] Created `studio/extensions/{__init__.py,models.py,manager.py}` (installed user/system discovery, enable/disable/prefs/uninstall, hardened zip install, `extensions.gnome.org` search, advisory conflict rules)
- [x] Refactored `studio/power/extension_manager.py` to delegate archive validation & download to `studio.extensions.manager`
- [x] Verified `tests/test_extensions_manager.py` + full suite (`63/63` pytest passing)

### Faz 5 — System & Hardware Information
- [x] Created `studio/system_info/{__init__.py,models.py,collector.py,exporter.py}` (general, CPU, RAM/swap/zram, GPU with safe `nvidia-smi` fallback, read-only storage mounts, battery/AC/power-profile, anonymized Text/JSON/Markdown export)
- [x] Verified `tests/test_system_info.py` + full suite (`67/67` pytest passing)

### Faz 6 — Advanced Desktop Settings
- [x] Created `studio/desktop_settings/{__init__.py,models.py,service.py}` (capability-gated GSettings catalog for windows, appearance, input, workspaces; pre-change schema/key/type/range/writability validation + post-write read-back; shortcut conflict detection)
- [x] Verified `tests/test_desktop_settings.py` + full suite (`69/69` pytest passing)

### Faz 7 — Power Management Completion
- [x] Created `studio/power/profiles_sleep.py` (power-profiles-daemon vs TLP conflict-safe detection & switching, capability-gated sleep/idle timers, 5-state hibernation readiness classifier)
- [x] Verified `tests/test_power_profiles_sleep.py` + full suite (`72/72` pytest passing)

### Faz 8 — Workspace Profiles Enhancements
- [x] Added `apply_extensions` in `studio/profiles/providers/extensions.py` and wired extension state restore + rollback into `restore.py` & `rollback.py` (never auto-installs missing extensions)
- [x] Verified `tests/test_faz8_profile_migration.py` + full suite (`73/73` pytest passing)

### Faz 9 — SourceDock Integration Contract (v2)
- [x] Created `studio/core/integration.py` (`CONTRACT_VERSION = 2`, `--page` alias normalization, 1 MiB / schema-1 JSON validation, SourceDock details/updates launchers, install plan builder)
- [x] Updated `main.py`, `docs/INTEGRATION.md`, and `tests/test_faz5_integration_and_packaging.py`
- [x] Verified `tests/test_integration_contract.py` + full suite (`76/76` pytest passing)

### Faz 10 — Flatpak Permission Manager
- [x] Created `studio/permissions/{__init__.py,models.py,flatpak.py}` (validated Flatpak app IDs, manifest vs user override parsing, risky flag classification, `--user`-scoped preview/apply/reset)
- [x] Verified `tests/test_flatpak_permissions.py` + full suite (`79/79` pytest passing)

### Faz 11 — System Maintenance & Health Center
- [x] Created `studio/maintenance/{__init__.py,models.py,service.py}` (safe cleanup candidate scanner with file lists & byte estimates, confirmation-gated executor, factual non-scored health checks)
- [x] Verified `tests/test_maintenance.py` + full suite (`81/81` pytest passing)

### Faz 12–15 — i18n Completeness & Comprehensive Test Suite
- [x] Added TR/EN translations in `i18n.py` for GNOME Extensions, System Information, Desktop Settings, Flatpak Permissions, and System Maintenance
- [x] Added `tests/test_i18n_completeness.py` verifying TR/EN key parity and non-empty strings
- [x] Verified full suite (`82/82` pytest passing)

### Faz 16–21 — CI/CD, Open-Source Docs & Release Readiness
- [x] Updated `.github/workflows/ci.yml` (`main` + `feat/**`, `compileall`, `pytest`, `.deb` `zorin_ui` verification)
- [x] Created `README.md`, `README.tr.md`, `CONTRIBUTING.md`, and `THIRD_PARTY_NOTICES.md`
- [x] Verified `compileall`, `82/82` pytest passing, and `bash build_deb.sh` (`dist/zorin-icon-settings_3.0.0_all.deb`)

### UI Integration, Visual QA & Clean-Env Verification
- [x] Built & wired 5 new GTK3 pages (`extensions_page.py`, `system_information_page.py`, `desktop_settings_page.py`, `permissions_page.py`, `maintenance_page.py`) + collapsible sidebar navigation + `--app-id` CLI deep-link
- [x] Completed `power_page.py` (`profiles_sleep.py`), `profiles_page.py` (`.pending_restore.json` recovery banner), and `overview_page.py` quick links
- [x] Added `tests/test_ui_pages_functional.py` (`86/86` pytest passing)
- [x] Verified completely isolated `git archive HEAD` build (`compileall`, `--integration-capabilities`, `bash build_deb.sh`, `CLEAN_UI_OK 17`)
- [x] Captured & inspected 14 light/dark screenshots in `artifacts/screenshots/v3-ui/`
- [x] Added `AGENTS.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `.github/` issue & PR templates
