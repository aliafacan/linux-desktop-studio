# Zorin Desktop Studio (v3.0.0)

GTK3 desktop management suite for Zorin OS and Ubuntu/GNOME, built on Zorin UI Kit (`MIT`).

- Turkish documentation: [README.tr.md](README.tr.md)

## Features

- **Overview**: Live metrics across applications, startup entries, user services, diagnostics, layouts, and SourceDock status.
- **Desktop**: Icon size/spacing tuning (when Zorin Desktop Icons extension is present), `.desktop` launcher editor, and layout presets with `DesktopWatcher`.
- **System**: Read-only application inventory (`schema: 1` export + SourceDock handoff), XDG autostart manager, systemd user services/timers, `/proc` metrics, `journalctl` user logs, and diagnostics.
- **Workspace**: Selective `.zdsprofile` backup, passive import, compatibility/diff preview, and rollback points.

## Run & Build

```bash
python3 main.py
./build_deb.sh
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md), and [docs/INTEGRATION.md](docs/INTEGRATION.md).
