# Requirements Traceability Audit (Faz 0–5)

| Requirement | Implementation | UI Access | Tests | Status | Limitations |
|---|---|---|---|---|---|
| Icon settings & live preview | `backend.py` (`IconSettingsBackend`) | İkon Ayarları | `test_backend_icon_settings.py` | Tamamlandı | Requires Zorin Desktop Icons extension (`enums.js`); isolated if missing |
| Desktop `.desktop` editor | `desktop_entries.py` (`DesktopEntryStore`) | Masaüstü Kısayolları | `test_desktop_entries.py` | Tamamlandı | — |
| Desktop layouts & autoload/watcher | `layout_store.py`, `desktop_layouts.py`, `autostart.py`, `desktop_watcher.py`, `studio/desktop/watcher_lock.py` | Masaüstü Yerleşimleri | `test_layout_store.py`, `test_desktop_layouts.py`, `test_autostart.py`, `test_desktop_watcher.py`, `test_faz2_*.py` | Tamamlandı | Requires `gio` / `ding.js` on host |
| Zorin UI Kit v0.4.1 shell & theme/scale | `studio/ui/theme_bridge.py`, `studio/ui/navigation.py`, `ui.py` | Tüm 11 sayfa + Ayarlar | `test_ui_kit_theme_and_nav.py`, `test_gtk_smoke.py` | Tamamlandı | Bundled MIT `zorin_ui` (`core`+`gtk3`+`_tokens`) in `.deb` |
| Read-only app inventory & schema:1 export | `studio/core/app_inventory.py`, `applications.py` | Uygulamalar | `test_faz2_inventory_autostart_watcher.py` | Tamamlandı | — |
| General XDG autostart manager | `studio/startup/xdg_autostart.py`, `studio/ui/pages/startup_page.py` | Başlangıç Uygulamaları | `test_faz2_inventory_autostart_watcher.py` | Tamamlandı | System files (`/etc/xdg/autostart`) never modified |
| Systemd user services & timers | `studio/startup/systemd_user.py`, `studio/ui/pages/services_page.py` | Arka Plan Servisleri | `test_faz3_systemd_process_journal_diag.py` | Tamamlandı | System units, sockets, critical GNOME units read-only |
| Process & interval CPU/RAM metrics | `studio/startup/process_metrics.py` | Arka Plan Servisleri | `test_faz3_systemd_process_journal_diag.py` | Tamamlandı | Unknown values shown as `Bilinmiyor`/`Unknown`, never faked |
| Journalctl logs & diagnostics | `studio/startup/journal_reader.py`, `diagnostics.py`, `diagnostics_page.py` | Tanılama | `test_faz3_systemd_process_journal_diag.py` | Tamamlandı | XDG-only entries may lack journal history |
| Workspace Profiles (`.zdsprofile`) | `studio/profiles/*`, `studio/ui/pages/profiles_page.py` | Profiller | `test_faz4_profiles.py` | Tamamlandı | WordCraft/Hotspot Switcher not in local workspace (unsupported) |
| SourceDock bidirectional integration | `main.py`, `app_inventory.py`, `app_manager/main.py`, `autostart_dialog.py` | Uygulamalar, Profiller | `test_faz5_integration_and_packaging.py` | Tamamlandı | — |
| Debian `.deb` (v3.0.0) | `build_deb.sh` | — | `dpkg-deb -I`, `dpkg-deb -x` isolated test | Tamamlandı | — |
| Flatpak full build (`flatpak-builder`) | `packaging/flatpak/*.json` | — | — | Doğrulanmadı | `flatpak-builder` not installed in local environment |
| Real Wayland / GNOME 46 VM session | — | — | Xvfb GTK smoke | Doğrulanmadı | Tested under Xvfb; real GNOME/Wayland VM pending |
