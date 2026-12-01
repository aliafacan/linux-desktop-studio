# Release Checklist (`v3.0.0-rc`)

- [x] Version `3.0.0` aligned in `constants.py`, `build_deb.sh`, `com.github.aliafacan.ZorinDesktopStudio.metainfo.xml`, `README.md`, `CHANGELOG.md`.
- [x] MIT `LICENSE` + vendored `zorin-ui-kit` (`vendor/zorin_ui/LICENSE`) included in `.deb`.
- [x] All **92** automated unit, security, and functional UI tests pass (`tests/`).
- [x] `dist/zorin-icon-settings_3.0.0_all.deb` built and verified in isolated `git archive HEAD` extraction without sibling repos or developer `PYTHONPATH`.
- [x] GitHub Actions CI workflow (`.github/workflows/ci.yml`) updated for `main` + `feat/**` using system `/usr/bin/python3 -m pytest`, `dpkg`, and `.deb` artifact upload.
- [x] Unverified GRUB/initramfs writes disabled in Release Candidate (`PRIVILEGED_GRUB_WRITE_ENABLED = False`).
- [ ] Full `flatpak-builder` build (manifest drafted; not yet built/verified in CI).
- [ ] Real GNOME 46 / Wayland + X11 desktop install, upgrade from `v2.1.0`, and paired SourceDock manual QA.
