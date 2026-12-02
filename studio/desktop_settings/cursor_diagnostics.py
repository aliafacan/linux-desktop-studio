"""Read-only cursor size and theme compatibility diagnostics."""

from __future__ import annotations

from configparser import ConfigParser
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

from gi.repository import Gio


@dataclass(frozen=True)
class CursorDiagnosticReport:
    gsettings_theme: str
    gsettings_size: int
    text_scaling_factor: float
    scaling_factor: int
    session_type: str
    env_vars: dict[str, str]
    xcursor_xrdb: dict[str, str]
    gtk_ini_values: dict[str, dict[str, str]]
    conflicts: tuple[str, ...]
    notes: tuple[str, ...]


def _read_gtk_ini(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    parser = ConfigParser()
    try:
        parser.read(path, encoding="utf-8")
    except Exception:
        return {}
    if not parser.has_section("Settings"):
        return {}
    result: dict[str, str] = {}
    for key in ("gtk-cursor-theme-name", "gtk-cursor-theme-size"):
        if parser.has_option("Settings", key):
            result[key] = parser.get("Settings", key).strip()
    return result


def collect_cursor_diagnostics() -> CursorDiagnosticReport:
    """Collect read-only cursor theme/size values across GNOME, XWayland, and GTK configs."""
    iface = Gio.Settings.new("org.gnome.desktop.interface")
    g_theme = str(iface.get_string("cursor-theme") or "")
    g_size = int(iface.get_int("cursor-size"))
    text_scale = float(iface.get_double("text-scaling-factor"))
    scale_factor = int(iface.get_uint("scaling-factor"))
    session_type = os.environ.get("XDG_SESSION_TYPE", "").strip().lower() or "unknown"

    safe_keys = (
        "XCURSOR_SIZE",
        "XCURSOR_THEME",
        "GDK_SCALE",
        "GDK_DPI_SCALE",
        "QT_SCALE_FACTOR",
    )
    env_vars = {k: os.environ.get(k, "") for k in safe_keys if os.environ.get(k, "")}

    xrdb_values: dict[str, str] = {}
    try:
        proc = subprocess.run(
            ["xrdb", "-query"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k_clean = k.strip()
                    if k_clean.lower().startswith("xcursor."):
                        xrdb_values[k_clean] = v.strip()
    except (OSError, subprocess.SubprocessError):
        pass

    gtk_ini = {
        "gtk-3.0": _read_gtk_ini(Path.home() / ".config/gtk-3.0/settings.ini"),
        "gtk-4.0": _read_gtk_ini(Path.home() / ".config/gtk-4.0/settings.ini"),
    }

    conflicts: list[str] = []
    if "XCURSOR_SIZE" in env_vars and env_vars["XCURSOR_SIZE"] != str(g_size):
        conflicts.append(
            f"XCURSOR_SIZE ({env_vars['XCURSOR_SIZE']}) != GSettings cursor-size ({g_size})"
        )
    if "XCURSOR_THEME" in env_vars and env_vars["XCURSOR_THEME"] != g_theme:
        conflicts.append(
            f"XCURSOR_THEME ({env_vars['XCURSOR_THEME']}) != GSettings cursor-theme ({g_theme})"
        )
    if "Xcursor.size" in xrdb_values and xrdb_values["Xcursor.size"] != str(g_size):
        conflicts.append(
            f"XWayland xrdb Xcursor.size ({xrdb_values['Xcursor.size']}) != GSettings ({g_size})"
        )
    for ver, vals in gtk_ini.items():
        if "gtk-cursor-theme-size" in vals and vals["gtk-cursor-theme-size"] != str(g_size):
            conflicts.append(
                f"{ver} settings.ini ({vals['gtk-cursor-theme-size']}) != GSettings ({g_size})"
            )

    notes = [
        "Wayland native (GTK3/GTK4) and XWayland/Qt/Electron apps can interpret logical vs physical cursor scaling differently.",
        "Desktop Studio interface scale and text-scaling-factor do not modify org.gnome.desktop.interface.cursor-size.",
        "Some apps require a full restart or re-login to pick up updated cursor sizes.",
    ]

    return CursorDiagnosticReport(
        gsettings_theme=g_theme,
        gsettings_size=g_size,
        text_scaling_factor=text_scale,
        scaling_factor=scale_factor,
        session_type=session_type,
        env_vars=env_vars,
        xcursor_xrdb=xrdb_values,
        gtk_ini_values=gtk_ini,
        conflicts=tuple(conflicts),
        notes=tuple(notes),
    )
