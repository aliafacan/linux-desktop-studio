# Third-Party Notices

Zorin Desktop Studio is licensed under the **MIT License** (`LICENSE`).

## Vendored Dependencies

- **Zorin UI Kit (`vendor/zorin_ui`)**
  - License: **MIT License** (`vendor/zorin_ui/LICENSE`)
  - Source version: `v0.4.1-1-g94e543b` (`vendor/zorin_ui/VENDORED_FROM.txt`)
  - Scope included: `core`, `gtk3`, `_tokens` (no GTK4 dependency).

## External Integrations & Optional Extensions

- **SourceDock** (optional companion application)
  - License: **GNU GPL v3**
  - Integration method: Out-of-process CLI invocation and `schema: 1` JSON interchange only (`docs/INTEGRATION.md`). No GPL-3.0 source code is bundled in this repository.
- **Hibernate Status Button (`hibernate-status@dromi`)**
  - License: **GNU GPL v2**
  - Installed optionally by the user from `extensions.gnome.org` into `~/.local/share/gnome-shell/extensions/` on explicit user action; not bundled in Zorin Desktop Studio packages.
