# RC Known Limitations

- Lock-screen theme changes may require signing out and back in before GNOME
  Shell reloads the resource.
- Theme support depends on a discovered GNOME mode JSON file and valid Shell
  theme resources. Unknown distributions and GNOME versions are not modified.
- `Hibernate`, `Reboot`, and `Power Off` remain disabled when systemd-logind
  reports that the action is unavailable. Polkit rules and inhibitors are not
  overridden.
- The power menu extension is user-scoped and intentionally refuses to replace
  a system extension with the same UUID.
- Flatpak theme writes are read-only because host system files are outside the
  sandbox. Wayland and X11 use the same logind path; shell reload behavior is
  desktop-session dependent.
- `flatpak-builder` is not installed in the current verification environment;
  the manifests were inspected but no Flatpak artifact is claimed as verified.
- Automated headless startup timing was inconclusive because the GTK window
  title was not discoverable through the X11 polling probe. Real desktop timing
  remains manual QA.
