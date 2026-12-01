# Desktop Studio design system

Desktop Studio uses GTK3 and the Desktop Studio brand from the vendored MIT
Zorin UI Kit. Semantic surface, text, accent, border and status colors come from
the UI Kit. The app-level theme bridge applies the selected GTK theme and the
90%, 100%, 110% or 125% font scale. The shared spacing scale provides 8 px for
related controls, 16 px between sections and 24 px for the main content inset.

## Navigation and page structure

The compact header carries the product name and window controls. The sidebar
groups destinations by task. Related views appear in native notebook tabs
with keyboard focus and a persistent selection. Below 920 px the sidebar
switches to icons and retains accessible names and tooltips. The application
settings and help remain available below the scrolling navigation.

Use the UI Kit page header for a concise title, optional description and a
wrapping action strip. Existing page controllers keep their state as users
move between destinations.

- **Settings** use `settings_group()` with `setting_row()`. Put titles and
  optional descriptions on the left and a keyboard-accessible control on the
  right. Give icon-only actions an accessible name and a tooltip.
- **Lists** use compact GTK list rows with `kit-list-card`. Provide search and
  filters where they help find entries. Keep actions and technical identifiers
  next to the selected entry or behind a details control.
- **Information** uses `section_title()` and `information_row()` for grouped
  label/value pairs. Values wrap and remain selectable.
- **Diagnostics** lead with results and actionable observations. Use
  expanders for technical details and `status_badge()` or an inline banner
  for meaningful states.

Use symbolic GTK icons for common actions. Use `suggested-action` for the
primary action and `destructive-action` for confirmed removal. Allow related
controls to wrap with `responsive_flowbox()` when the window is narrow.

## Product polish

The window title follows the active destination. Sidebar branding remains
visible when the sidebar is expanded. Overview, System Information, Desktop
Settings, Power and Help use a centered reading column of up to 1010 px.
Inventory and list pages use the available width.

Overview distinguishes device identity, measured resource use, relevant
warnings, recent activity and compact shortcuts. CPU use is calculated from
two Linux counters rather than from load average. System Information adds
memory and storage indicators and keeps technical rows expandable.
Desktop Settings offers a native font chooser and structured window-button
placement. Individual undo controls appear while a reversible change exists.
The defaults for individual settings are available under the technical section.

The [polish comparison](../artifacts/ui-polish/before-after.png) uses the first
redesign as its baseline. [Fixture captures](../artifacts/ui-polish/fixtures/)
cover Turkish and English in both themes and a 640×480 window at 125% scale.
Example application, extension and permission data support populated states.
[Real integration evidence](../artifacts/ui-polish/real/) was captured
separately using the installed SourceDock baseline and the new development or
extracted receiver in isolated X11 sessions.
