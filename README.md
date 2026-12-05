<p align="center">
  <img src="assets/zorin-desktop-studio.svg" alt="Desktop Studio Logo" width="88" />
</p>

<h1 align="center">Desktop Studio</h1>

<p align="center">
  An open-source desktop customization and system management center for Linux, designed for GNOME and Ubuntu-based distributions.
</p>

<p align="center">
  <a href="https://github.com/aliafacan/zorin-desktop-studio/actions/workflows/ci.yml">
    <img src="https://github.com/aliafacan/zorin-desktop-studio/actions/workflows/ci.yml/badge.svg?branch=feat/v3-ui-reference-redesign" alt="CI Status" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License" />
  </a>
  <a href="https://github.com/aliafacan/zorin-desktop-studio/releases">
    <img src="https://img.shields.io/badge/Latest%20Release-v2.1.0-green.svg" alt="Latest Stable Release v2.1.0" />
  </a>
  <img src="https://img.shields.io/badge/Next-v3.0.0--rc-orange.svg" alt="v3.0.0 Release Candidate" />
</p>

<p align="center">
  <a href="README.tr.md">Türkçe Dokümantasyon</a>
</p>

---

## Screenshots

| Overview (Light) | System Information (Light) |
|---|---|
| ![Overview Light](docs/screenshots/overview_light.png) | ![System Information Light](docs/screenshots/system_information_light.png) |

| GNOME Extensions (Dark) | Power Management (Dark) |
|---|---|
| ![GNOME Extensions Dark](docs/screenshots/extensions_dark.png) | ![Power Management Dark](docs/screenshots/power_dark.png) |

| Desktop Settings (Light) | Flatpak Permissions (Light) |
|---|---|
| ![Desktop Settings Light](docs/screenshots/desktop_settings_light.png) | ![Flatpak Permissions Light](docs/screenshots/permissions_light.png) |

## Features

Desktop Studio was first developed for Zorin OS and keeps its first-class Zorin
integrations while expanding toward capability-driven support for Linux GNOME
systems. It is an independent MIT-licensed project; SourceDock remains the
separate package-management application.

- **Overview & Navigation:** Responsive collapsible sidebar built with vendored **Zorin UI Kit** (`core`, `gtk3`, `_tokens`), live metrics, quick actions, and action history.
- **Desktop Customization:**
  - Desktop icon sizing/spacing, `.desktop` launcher editor, and workspace icon layout backup/restore.
  - **Advanced Desktop Settings:** Capability-gated GSettings controls (windows, appearance, input, workspaces) with schema/key/type/range/writability checks and revert/reset.
  - **GNOME Extensions Manager:** Inspect user & system extensions, verify GNOME Shell version compatibility, detect overlapping dock/keep-awake conflicts, and safely install/remove user extensions.
  - **Lock Screen:** Theme and managed lock-screen power controls are grouped under the application Settings page; application/package management remains delegated to SourceDock.
- **System & Diagnostics:**
  - **System & Hardware Information:** Read-only OS, CPU, RAM/Swap/zram, multi-GPU (safe `nvidia-smi` fallback), storage mounts, battery health, and anonymized Text/Markdown/JSON report export.
  - **Applications, Startup & User Services:** On-demand read-only inventory, XDG autostart management, and `systemd --user` service controls. Package operations remain in SourceDock.
  - **Flatpak App Permissions:** Manifest vs `--user` override inspection, risky permission warnings (`host`, `x11`, `device=all`), and confirmation-gated overrides.
  - **Power Management:** Hibernation readiness diagnostics (`CanHibernate`, swap, resume, Secure Boot, NVIDIA), power profiles (`power-profiles-daemon` / TLP conflict guard), sleep timers, and Polkit rule inspection. *(Privileged GRUB/initramfs writes are disabled in the v3.0.0-rc build pending root-owned backup storage.)*
  - **Lock Screen:** GNOME mode theme-resource discovery with JSON backups/restore, package-update reversion detection, and a separately managed `lock-power@aliafacan.dev` user extension. System extensions are never shadow-copied or modified.
  - **System Maintenance & Diagnostics:** Factual health checks (no artificial scores), redacted user journal viewer, and user-confirmed cache cleanup.
- **Workspace Profiles (`.zdsprofile`):** Portable profile export/import, compatibility checks, diff preview, extension state restore, write-ahead rollback snapshots, and crash recovery.
- **SourceDock Integration:** Versioned out-of-process CLI/JSON contract (`contract_version: 2`, [docs/INTEGRATION.md](docs/INTEGRATION.md)) preserving strict MIT vs GPL-3.0 boundaries. Works standalone when SourceDock is absent.

## System Requirements

- Ubuntu / Zorin OS 17+ or Debian-based GNOME Linux distribution
- Python `>= 3.10`, `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-glib-2.0`
- Optional: `gnome-extensions`, `flatpak`, `powerprofilesctl`, `nvidia-smi`, `sourcedock`

## Installation & Running from Source

```bash
git clone https://github.com/aliafacan/zorin-desktop-studio.git
cd zorin-desktop-studio
python3 main.py
```

Or build and install the Debian package:

```bash
bash build_deb.sh
sudo apt install ./dist/zorin-icon-settings_3.0.0_all.deb
```

## Development, Testing & Architecture

```bash
python3 -m compileall -q main.py ui.py studio tests
xvfb-run -a env PYTHONPATH=.:vendor:/usr/lib/python3/dist-packages pytest -v tests/
```

- **Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Security Model:** [SECURITY.md](SECURITY.md) & [docs/SECURITY.md](docs/SECURITY.md)
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) & [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- **Third-Party Notices:** [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

## Compatibility Matrix & Known Limitations

| Area | Status | Notes |
|---|---|---|
| Zorin OS 17 / 18 (GNOME 43–46) | Supported | Primary target; Wayland & X11 session info supported |
| Automated Test Suite (Xvfb) | **144 passing** | Current local verification; CI runs the same suite |
| Debian `.deb` Packaging | Verified | Bundles vendored MIT `zorin_ui` |
| Flatpak Manifest | Drafted | `flatpak-builder` build not yet verified; host theme writes remain disabled in the sandbox |
| GRUB / initramfs Writes | Disabled in RC | Read-only hibernation diagnostics & power profiles active |
| Real-hardware Manual QA | Pending | `pkexec` Polkit, live `hibernate`, and paired SourceDock clicks require desktop testing |

## Roadmap

- Complete real-hardware Wayland/X11 + paired SourceDock manual QA for `v3.0.0` GA.
- Verify `flatpak-builder` pipeline and Flathub metadata.
- Root-owned helper for privileged GRUB/initramfs writes.

## Disk Health Center

Desktop Studio can inventory physical drives, display real SMART/NVMe health data,
track local measurement history, and export redacted reports. Monitoring and
notifications are optional and disabled by default. See the [Disk Health guide](docs/USER_GUIDE.md#disk-health) for supported data sources and access behavior.
