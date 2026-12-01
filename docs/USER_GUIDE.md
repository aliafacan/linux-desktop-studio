# User Guide (Zorin Desktop Studio 3.0.0)

- **Overview**: Live summary of installed apps, active startup entries, running/failed user services, diagnostics, saved layouts, and SourceDock availability.
- **Desktop**: Tune icon size/spacing (when Zorin Desktop Icons extension is present), edit `.desktop` launchers, and save/restore/autoload icon layouts.
- **System**: Browse read-only app inventory (and export SourceDock `schema: 1` JSON), manage XDG autostart entries, inspect/control eligible systemd user services/timers, and review diagnostics & `journalctl` user logs.
- **Workspace Profiles**: Create selective `.zdsprofile` backups, import passively, compare with target system, approve risky changes explicitly, and restore via rollback points.
- **Settings**: Switch `system` / `dark` / `light` theme, `90%`–`125%` UI scale, and `tr` / `en` language.

## Disk Health

Open **System → Disk Health** or run `zorin-icon-settings --page disk-health`.
The selector lists physical drives. The Partitions tab links those drives to
their filesystems and shows used and available space when Linux reports it.
SMART readings and disk usage are displayed separately.

The first visit reads the selected drive. **Measure all drives** refreshes each
drive. The inventory comes from `lsblk`, with measurements from JSON reported
by `smartctl` or `nvme smart-log`. Desktop Studio can also read cached SMART
measurements from UDisks. When a device requires access, **Authorize measurement**
requests a refresh through UDisks and the system's Polkit agent. Install
`smartmontools`, `nvme-cli` and `udisks2` for the broadest native support.
USB bridges and sandboxed builds may expose only the inventory.

**Monitoring** lets you choose an interval and enable desktop notifications.
Both start disabled. Background reads use existing access and skip uncertain
USB rotational devices. ATA standby checks avoid deliberately waking disks.
History keeps up to 1,000 successful samples across drives in
`${XDG_DATA_HOME:-~/.local/share}/zorin-desktop-studio/disk-health.json`.
A drive needs a persistent hardware identifier to keep its history.
The History tab filters samples and lets you delete the selected drive's data.

The Self-tests tab shows supported operations and reported results. Starting
or aborting a test requires confirmation and uses the system's UDisks policy.
An NVMe self-test can cover all namespaces on the same controller.
Self-tests can affect performance.

Export TXT, JSON, CSV or Markdown. You can include measurement history and
redacted raw SMART data. Exports omit mount paths and device identifiers such
as serial numbers by default. The app keeps measurements and reports local.
