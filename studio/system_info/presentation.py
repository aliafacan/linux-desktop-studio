"""Small read-only probes and display labels for the system summary."""

from pathlib import Path

_DEVICE_PATHS = (Path("/sys/class/dmi/id/product_name"), Path("/proc/device-tree/model"))
_GENERIC_MODELS = {"default string", "system product name", "to be filled by o.e.m.", "not applicable"}


def device_model() -> str:
    for path in _DEVICE_PATHS:
        try:
            model = path.read_text(errors="replace").strip("\x00 \n\t")
        except OSError:
            continue
        if model and model.casefold() not in _GENERIC_MODELS:
            return model
    return ""


def desktop_name(identifier: str) -> str:
    names = {"zorin": "Zorin Desktop", "gnome": "GNOME", "kde": "KDE Plasma",
             "xfce": "Xfce", "cinnamon": "Cinnamon", "mate": "MATE", "lxqt": "LXQt"}
    for part in identifier.split(":"):
        if part.casefold() in names:
            return names[part.casefold()]
    return identifier


def session_name(identifier: str) -> str:
    return {"x11": "X11", "wayland": "Wayland"}.get(identifier.casefold(), identifier)


def cpu_counters(path: Path = Path("/proc/stat")) -> tuple[int, int] | None:
    try:
        with path.open(encoding="ascii") as proc_stat:
            label, *fields = proc_stat.readline().split()
        values = tuple(int(value) for value in fields[:8])
        if label != "cpu" or len(values) < 4:
            return None
        idle = sum(values[3:5])
        return sum(values), idle
    except (OSError, ValueError):
        return None


def cpu_utilization(previous: tuple[int, int] | None, current: tuple[int, int] | None) -> float | None:
    if previous is None or current is None:
        return None
    elapsed = current[0] - previous[0]
    idle = current[1] - previous[1]
    return (elapsed - idle) / elapsed if elapsed > 0 and 0 <= idle <= elapsed else None
