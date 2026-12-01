# UI & Backend Integration Audit (`feat/v3-production-readiness`)

This table records the honest status of every v3.0.0 feature across Backend, GTK3 UI, Integration, Automated Tests, Real System Verification, and Packaging.

| Feature | Backend | GTK3 UI | Backend ↔ UI Integration | Automated Tests | Real System Verified | Package Verified |
|---|---|---|---|---|---|---|
| Overview (`overview_page.py`) | Done | Done | Partial (needs new v3 module cards) | Yes (smoke) | Pending | Yes (`.deb`) |
| Icon Settings (`icon_settings_page.py`) | Done | Done | Done | Yes | Yes (X11/Zorin) | Yes |
| Desktop Launchers (`shortcuts_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| Desktop Layouts (`layouts_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| Applications Inventory (`applications_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| Startup Apps (`startup_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| User Services (`services_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| Diagnostics (`diagnostics_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| Action History (`history_page.py`) | Done | Done | Done | Yes | Yes | Yes |
| **GNOME Extensions** (`studio/extensions/`) | Done | **Missing** | **Not wired** | Backend only | Pending | Pending |
| **System Information** (`studio/system_info/`) | Done | **Missing** | **Not wired** | Backend only | Pending | Pending |
| **Desktop Settings** (`studio/desktop_settings/`) | Done | **Missing** | **Not wired** | Backend only | Pending | Pending |
| **Power Management** (`studio/power/`) | Done | Partial (`power_page.py`) | Partial (`profiles_sleep.py` not wired) | Backend only for profiles/sleep | Pending | Pending |
| **Flatpak Permissions** (`studio/permissions/`) | Done | **Missing** | **Not wired** | Backend only | Pending | Pending |
| **System Maintenance** (`studio/maintenance/`) | Done | **Missing** | **Not wired** | Backend only | Pending | Pending |
| **Workspace Profiles** (`studio/profiles/`) | Done | Partial (`profiles_page.py`) | Partial (`extensions` + `.pending_restore.json` recovery not wired) | Backend + basic UI | Pending | Pending |
| **SourceDock Integration** (`studio/core/integration.py`) | Done (`v2`) | Partial | Partial (`--app-id` deep-link + UI triggers) | CLI contract tested | Pending | Pending |
