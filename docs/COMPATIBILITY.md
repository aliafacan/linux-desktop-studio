# Compatibility Matrix

Desktop Studio is an independent MIT-licensed Linux application. It was first
developed for Zorin OS and now targets GNOME and Ubuntu-based systems through
runtime capability detection. Distribution names alone never enable a feature.

| Environment / capability | Status | Evidence and boundary |
|---|---|---|
| Zorin OS 18.x + GNOME 46 | Automated tests; real desktop QA pending | Primary target. Lock-screen theme and managed power paths require the detected GNOME mode, helper, logind, and extension compatibility. |
| Ubuntu 24.04 + GNOME | Automated Xvfb tests; real GNOME QA pending | General GTK/GSettings/systemd paths are capability-gated. Lock-screen mode resources are detected, not assumed. |
| Ubuntu newer LTS / Debian GNOME / Fedora GNOME | Partially supported; not fully tested | Common services use detected binaries and D-Bus. GNOME-specific mode and extension behavior remains read-only until validated. |
| Wayland / X11 | Partially supported | Session type is reported. Logind and user services are session-independent; Shell reload behavior needs manual QA. |
| systemd-logind / user systemd | Capability-gated | Actions and service controls are disabled when the relevant service or D-Bus endpoint is unavailable. |
| Flatpak | Partially supported | Permissions can be inspected within the sandbox. Host GNOME mode writes and arbitrary system management are intentionally unavailable. |
| SMART/NVMe tools | Capability-gated | Disk health exposes only sources detected at runtime (`smartctl`, `nvme`, UDisks). |
| KDE, Cinnamon, Xfce, COSMIC, Pantheon | General features only | GNOME Shell, GNOME extension, and GNOME mode operations are not run. No non-GNOME backend is claimed. |

The Ubuntu 24.04 CI job uses Xvfb and validates code paths; it is not a claim
of a complete real Ubuntu GNOME desktop session. See [RC_MANUAL_QA.md](RC_MANUAL_QA.md)
for the remaining live-session checks.
