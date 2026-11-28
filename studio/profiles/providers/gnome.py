"""Whitelisted GNOME appearance and window/workspace GSettings provider."""

from __future__ import annotations

from typing import Any

from studio.profiles.models import DiffEntry

APPEARANCE_KEYS: tuple[tuple[str, str], ...] = (
    ("org.gnome.desktop.interface", "gtk-theme"),
    ("org.gnome.desktop.interface", "icon-theme"),
    ("org.gnome.desktop.interface", "color-scheme"),
    ("org.gnome.desktop.interface", "cursor-theme"),
    ("org.gnome.desktop.interface", "cursor-size"),
    ("org.gnome.desktop.interface", "font-name"),
    ("org.gnome.desktop.interface", "document-font-name"),
    ("org.gnome.desktop.interface", "monospace-font-name"),
    ("org.gnome.desktop.interface", "text-scaling-factor"),
    ("org.gnome.desktop.interface", "enable-animations"),
    ("org.gnome.desktop.wm.preferences", "button-layout"),
    ("org.gnome.desktop.background", "picture-uri"),
    ("org.gnome.desktop.background", "picture-uri-dark"),
    ("org.gnome.desktop.background", "picture-options"),
)

WINDOW_KEYS: tuple[tuple[str, str], ...] = (
    ("org.gnome.desktop.wm.preferences", "action-double-click-titlebar"),
    ("org.gnome.desktop.wm.preferences", "focus-mode"),
    ("org.gnome.desktop.wm.preferences", "num-workspaces"),
    ("org.gnome.mutter", "dynamic-workspaces"),
    ("org.gnome.mutter", "edge-tiling"),
    ("org.gnome.mutter", "center-new-windows"),
    ("org.gnome.shell", "favorite-apps"),
)


class GSettingsBackend:
    """Safe Gio.Settings wrapper validating schema, key, GVariant type, writability, and range."""

    def _lookup_schema(self, schema_id: str, path: str | None = None):
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        source = Gio.SettingsSchemaSource.get_default()
        if source is None:
            return None
        schema = source.lookup(schema_id, True)
        if schema is None:
            return None
        if path:
            return Gio.Settings.new_with_path(schema_id, path), schema
        return Gio.Settings.new(schema_id), schema

    def read_key(self, schema_id: str, key: str, path: str | None = None) -> tuple[bool, str, Any]:
        """Return (exists, gvariant_type_str, python_value)."""
        found = self._lookup_schema(schema_id, path=path)
        if found is None:
            return False, "", None
        settings, schema = found
        if not schema.has_key(key):
            return False, "", None
        schema_key = schema.get_key(key)
        vtype = schema_key.get_value_type().dup_string()
        variant = settings.get_value(key)
        return True, vtype, variant.unpack()

    def check_key_compatibility(
        self, schema_id: str, key: str, expected_type: str, value: Any, path: str | None = None
    ) -> tuple[str, str]:
        """Validate schema, key, GVariant type, range, and writability."""
        found = self._lookup_schema(schema_id, path=path)
        if found is None:
            return "missing_dependency", f"Missing GSettings schema: {schema_id}"
        settings, schema = found
        if not schema.has_key(key):
            return "unsupported", f"Key {key} not present in {schema_id}"
        schema_key = schema.get_key(key)
        actual_type = schema_key.get_value_type().dup_string()
        if expected_type and actual_type != expected_type:
            return "incompatible", f"GVariant type mismatch: expected {expected_type}, got {actual_type}"
        if not settings.is_writable(key):
            return "incompatible", f"Key {schema_id}.{key} is not writable"
        try:
            from gi.repository import GLib

            variant = GLib.Variant(actual_type, value)
            if not schema_key.range_check(variant):
                return "incompatible", f"Value out of allowed range for {schema_id}.{key}"
        except Exception as exc:
            return "incompatible", f"Invalid GVariant value for {schema_id}.{key}: {exc}"
        return "ok", ""

    def write_key(self, schema_id: str, key: str, type_str: str, value: Any, path: str | None = None) -> None:
        status, reason = self.check_key_compatibility(schema_id, key, type_str, value, path=path)
        if status != "ok":
            raise ValueError(reason)
        from gi.repository import GLib

        settings, _schema = self._lookup_schema(schema_id, path=path)
        variant = GLib.Variant(type_str, value)
        if not settings.set_value(key, variant):
            raise RuntimeError(f"Failed to set {schema_id}.{key}")


def _collect_keys(key_list: tuple[tuple[str, str], ...], backend: GSettingsBackend) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for schema_id, key in key_list:
        ok, vtype, val = backend.read_key(schema_id, key)
        if not ok:
            warnings.append(f"Unavailable key skipped: {schema_id}.{key}")
            continue
        items.append({"schema": schema_id, "key": key, "type": vtype, "value": val})
    return {"schema": 1, "entries": items, "warnings": warnings}


def _compare_keys(component: str, payload: dict[str, Any], backend: GSettingsBackend) -> list[DiffEntry]:
    diffs: list[DiffEntry] = []
    for entry in payload.get("entries", []):
        schema_id = str(entry.get("schema", ""))
        key = str(entry.get("key", ""))
        vtype = str(entry.get("type", ""))
        pval = entry.get("value")
        compat, reason = backend.check_key_compatibility(schema_id, key, vtype, pval)
        ok, _cur_type, cur_val = backend.read_key(schema_id, key)
        if compat != "ok":
            status = compat if compat in {"missing_dependency", "incompatible", "unsupported"} else "incompatible"
            diffs.append(
                DiffEntry(
                    component=component,
                    item_id=f"{schema_id}.{key}",
                    label=f"{schema_id} → {key}",
                    current_value=repr(cur_val) if ok else "—",
                    profile_value=repr(pval),
                    status=status,  # type: ignore[arg-type]
                    detail=reason,
                    selected=False,
                )
            )
            continue
        status = "same" if cur_val == pval else "changed"
        diffs.append(
            DiffEntry(
                component=component,
                item_id=f"{schema_id}.{key}",
                label=f"{schema_id} → {key}",
                current_value=repr(cur_val),
                profile_value=repr(pval),
                status=status,  # type: ignore[arg-type]
                selected=(status == "changed"),
            )
        )
    return diffs


def collect_appearance(backend: GSettingsBackend | None = None) -> dict[str, Any]:
    return _collect_keys(APPEARANCE_KEYS, backend or GSettingsBackend())


def collect_windows(backend: GSettingsBackend | None = None) -> dict[str, Any]:
    return _collect_keys(WINDOW_KEYS, backend or GSettingsBackend())


def compare_gnome_component(
    component: str, payload: dict[str, Any], backend: GSettingsBackend | None = None
) -> list[DiffEntry]:
    return _compare_keys(component, payload, backend or GSettingsBackend())


def apply_gnome_entries(
    payload: dict[str, Any],
    selected_ids: set[str],
    backend: GSettingsBackend | None = None,
) -> tuple[list[str], list[str], dict[str, Any]]:
    """Apply selected GSettings entries and return (succeeded, failed, backup_entries)."""
    gs = backend or GSettingsBackend()
    succeeded: list[str] = []
    failed: list[str] = []
    backup: list[dict[str, Any]] = []
    for entry in payload.get("entries", []):
        schema_id = str(entry.get("schema", ""))
        key = str(entry.get("key", ""))
        vtype = str(entry.get("type", ""))
        pval = entry.get("value")
        item_id = f"{schema_id}.{key}"
        if item_id not in selected_ids:
            continue
        ok, cur_type, cur_val = gs.read_key(schema_id, key)
        if ok:
            backup.append({"schema": schema_id, "key": key, "type": cur_type, "value": cur_val})
        try:
            gs.write_key(schema_id, key, vtype, pval)
            succeeded.append(item_id)
        except Exception:
            failed.append(item_id)
    return succeeded, failed, {"entries": backup}
