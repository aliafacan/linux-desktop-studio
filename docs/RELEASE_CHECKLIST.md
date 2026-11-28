# Release Checklist (v3.0.0)

- [x] Version `3.0.0` aligned in `constants.py`, `build_deb.sh`, `com.github.aliafacan.ZorinDesktopStudio.metainfo.xml`, `README.md`, `CHANGELOG.md`.
- [x] MIT `LICENSE` + bundled `zorin-ui-kit` `LICENSE.zorin-ui-kit` included in `.deb`.
- [x] All 34 automated tests pass (`tests/`).
- [x] `dist/zorin-icon-settings_3.0.0_all.deb` built and verified in isolated extraction without developer `PYTHONPATH`.
- [x] GitHub Actions CI workflow added (`.github/workflows/ci.yml`).
- [ ] Full `flatpak-builder` build (not run locally; `flatpak-builder` not installed).
- [ ] Real GNOME 46 / Wayland VM install & upgrade QA.
