"""Flatpak permission parser and safe user-scope override runner."""

from __future__ import annotations

import re

from studio.core.commands import run_command, which_binary
from studio.permissions.models import (
    FlatpakAppEntry,
    FlatpakPermissionsSnapshot,
    PermissionChangePreview,
)

_APP_ID_RE = re.compile(r"^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){1,12}$")

_RISKY_FILESYSTEMS = frozenset({"host", "host:rw", "host-os", "host-etc", "home", "home:rw"})
_RISKY_SOCKETS = frozenset({"x11", "session-bus", "system-bus"})
_RISKY_DEVICES = frozenset({"all"})


def validate_flatpak_app_id(app_id: str) -> str:
    cleaned = (app_id or "").strip()
    if not cleaned or ".." in cleaned or not _APP_ID_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid Flatpak application ID: {app_id!r}")
    return cleaned


def list_flatpak_apps() -> list[FlatpakAppEntry]:
    if which_binary("flatpak") is None:
        return []
    res = run_command(
        ["flatpak", "list", "--app", "--columns=application,name,installation"],
        timeout=10.0,
    )
    if not res.ok:
        return []
    apps: list[FlatpakAppEntry] = []
    for line in res.stdout.splitlines():
        parts = [p.strip() for p in line.split("\t")]
        if not parts or not parts[0]:
            continue
        app_id = parts[0]
        name = parts[1] if len(parts) > 1 and parts[1] else app_id
        inst = parts[2] if len(parts) > 2 and parts[2] else "system"
        apps.append(FlatpakAppEntry(app_id=app_id, name=name, installation=inst))
    return apps


def parse_flatpak_permissions_ini(text: str) -> dict[str, dict[str, str]]:
    """Parse Flatpak INI-like permission output into {section: {key: value}}."""
    sections: dict[str, dict[str, str]] = {}
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
            sections.setdefault(current, {})
            continue
        if "=" in line and current:
            k, v = line.split("=", 1)
            sections[current][k.strip()] = v.strip()
    return sections


def _split_list(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(item.strip() for item in raw.split(";") if item.strip())


def classify_risky_permissions(
    filesystems: tuple[str, ...],
    sockets: tuple[str, ...],
    devices: tuple[str, ...],
) -> tuple[str, ...]:
    risks: list[str] = []
    for fs in filesystems:
        if fs in _RISKY_FILESYSTEMS or fs.startswith("/"):
            risks.append(f"filesystem={fs}")
    for sock in sockets:
        if sock in _RISKY_SOCKETS:
            risks.append(f"socket={sock}")
    for dev in devices:
        if dev in _RISKY_DEVICES:
            risks.append(f"device={dev}")
    return tuple(risks)


def get_app_permissions(app_id: str) -> FlatpakPermissionsSnapshot:
    valid_id = validate_flatpak_app_id(app_id)
    if which_binary("flatpak") is None:
        return FlatpakPermissionsSnapshot(valid_id, (), (), (), {}, False, ())

    manifest_res = run_command(["flatpak", "info", "--show-permissions", valid_id], timeout=8.0)
    override_res = run_command(["flatpak", "override", "--user", "--show", valid_id], timeout=8.0)

    manifest_sec = parse_flatpak_permissions_ini(manifest_res.stdout if manifest_res.ok else "")
    override_sec = parse_flatpak_permissions_ini(override_res.stdout if override_res.ok else "")

    ctx = dict(manifest_sec.get("Context", {}))
    ctx.update(override_sec.get("Context", {}))
    env = dict(manifest_sec.get("Environment", {}))
    env.update(override_sec.get("Environment", {}))

    sockets = _split_list(ctx.get("sockets"))
    devices = _split_list(ctx.get("devices"))
    filesystems = _split_list(ctx.get("filesystems"))
    has_overrides = bool(override_res.ok and override_res.stdout.strip())
    risks = classify_risky_permissions(filesystems, sockets, devices)
    return FlatpakPermissionsSnapshot(
        app_id=valid_id,
        sockets=sockets,
        devices=devices,
        filesystems=filesystems,
        env_vars=env,
        has_user_overrides=has_overrides,
        risky_flags=risks,
    )


def preview_override_change(
    app_id: str,
    *,
    category: str,
    value: str,
    allow: bool,
) -> PermissionChangePreview:
    """Build a safe `--user` flatpak override command preview with risk classification."""
    valid_id = validate_flatpak_app_id(app_id)
    clean_val = value.strip()
    if not clean_val or "\n" in clean_val or "\x00" in clean_val:
        raise ValueError("Invalid override value")

    flag_map = {
        "filesystem": ("--filesystem", "--nofilesystem"),
        "socket": ("--socket", "--nosocket"),
        "device": ("--device", "--nodevice"),
        "share": ("--share", "--unshare"),
    }
    if category not in flag_map:
        raise ValueError(f"Unsupported permission category: {category}")
    pos_flag, neg_flag = flag_map[category]
    flag = f"{pos_flag if allow else neg_flag}={clean_val}"
    argv = ("flatpak", "override", "--user", flag, valid_id)

    risky = False
    reason = ""
    if allow:
        if category == "filesystem" and (clean_val in _RISKY_FILESYSTEMS or clean_val.startswith("/")):
            risky = True
            reason = f"Broad host/filesystem access ({clean_val}) reduces sandbox isolation."
        elif category == "socket" and clean_val in _RISKY_SOCKETS:
            risky = True
            reason = f"Socket access ({clean_val}) weakens sandbox isolation."
        elif category == "device" and clean_val in _RISKY_DEVICES:
            risky = True
            reason = "Full device access (--device=all) grants broad hardware access."
    return PermissionChangePreview(app_id=valid_id, argv=argv, risky=risky, risk_reason=reason)


def apply_user_override(preview: PermissionChangePreview) -> tuple[bool, str]:
    res = run_command(preview.argv, timeout=10.0)
    if res.ok:
        return True, f"Applied user override for {preview.app_id}"
    return False, (res.stderr or res.stdout or "flatpak override failed").strip()


def reset_user_overrides(app_id: str) -> tuple[bool, str]:
    valid_id = validate_flatpak_app_id(app_id)
    res = run_command(["flatpak", "override", "--user", "--reset", valid_id], timeout=10.0)
    if res.ok:
        return True, f"Reset user overrides for {valid_id}"
    return False, (res.stderr or res.stdout or "flatpak override --reset failed").strip()
