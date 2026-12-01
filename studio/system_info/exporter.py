"""Anonymized system report exporter (Text, JSON, Markdown)."""

from __future__ import annotations

from dataclasses import replace
import getpass
import json
from pathlib import Path
import re
import socket

from studio.core.redaction import redact_sensitive_text
from studio.system_info.models import SystemSnapshot

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
_HOME_RE = re.compile(r"/home/[A-Za-z0-9._-]+")


def anonymize_text(text: str, *, username: str | None = None, hostname: str | None = None) -> str:
    """Mask personal and network identifiers from diagnostic/system report text."""
    result = redact_sensitive_text(text)
    user = username or getpass.getuser()
    host = hostname or socket.gethostname()
    if user:
        result = result.replace(user, "[USER]")
    if host:
        result = result.replace(host, "[HOST]")
    result = _HOME_RE.sub("/home/[USER]", result)
    result = _IPV4_RE.sub("[IP]", result)
    result = _MAC_RE.sub("[MAC]", result)
    return result


def anonymize_snapshot(snapshot: SystemSnapshot) -> SystemSnapshot:
    """Return a copy of SystemSnapshot with hostname and sensitive mount points masked."""
    gen = replace(snapshot.general, hostname="[HOST]")
    storage = tuple(
        replace(
            m,
            mount_point=_HOME_RE.sub("/home/[USER]", m.mount_point),
        )
        for m in snapshot.storage
    )
    return replace(snapshot, general=gen, storage=storage)


def _gib(num_bytes: int) -> str:
    return f"{num_bytes / (1024 ** 3):.2f} GiB"


def export_system_report(
    snapshot: SystemSnapshot,
    fmt: str = "text",
    *,
    anonymize: bool = True,
) -> str:
    """Render a SystemSnapshot as 'text', 'json', or 'markdown' (local preview/export only)."""
    snap = anonymize_snapshot(snapshot) if anonymize else snapshot
    normalized = fmt.strip().lower()

    if normalized == "json":
        raw = json.dumps(snap.to_dict(), indent=2, ensure_ascii=False)
        return anonymize_text(raw, hostname=snapshot.general.hostname) if anonymize else raw

    lines: list[str] = []
    if normalized == "markdown":
        lines.extend(
            [
                "# Zorin Desktop Studio — System Report",
                "",
                "## General",
                f"- **Distro:** {snap.general.distro} ({snap.general.distro_version})",
                f"- **Kernel:** {snap.general.kernel} ({snap.general.arch})",
                f"- **Hostname:** {snap.general.hostname}",
                f"- **Desktop:** {snap.general.desktop_env} / GNOME {snap.general.gnome_shell_version or 'N/A'} ({snap.general.session_type})",
                "",
                "## CPU & Memory",
                f"- **CPU:** {snap.cpu.model} ({snap.cpu.physical_cores}C/{snap.cpu.logical_cores}T)",
                f"- **RAM:** {_gib(snap.memory.used_bytes)} / {_gib(snap.memory.total_bytes)}",
                f"- **Swap:** {_gib(snap.memory.swap_used_bytes)} / {_gib(snap.memory.swap_total_bytes)}",
            ]
        )
    else:
        lines.extend(
            [
                "Zorin Desktop Studio — System Report",
                f"Distro: {snap.general.distro} ({snap.general.distro_version})",
                f"Kernel: {snap.general.kernel} ({snap.general.arch})",
                f"Hostname: {snap.general.hostname}",
                f"Desktop: {snap.general.desktop_env} / GNOME {snap.general.gnome_shell_version or 'N/A'} ({snap.general.session_type})",
                f"CPU: {snap.cpu.model} ({snap.cpu.physical_cores}C/{snap.cpu.logical_cores}T)",
                f"RAM: {_gib(snap.memory.used_bytes)} / {_gib(snap.memory.total_bytes)}",
                f"Swap: {_gib(snap.memory.swap_used_bytes)} / {_gib(snap.memory.swap_total_bytes)}",
            ]
        )

    for gpu in snap.gpus:
        lines.append(f"GPU: {gpu.name} ({gpu.vendor}, driver={gpu.driver or 'n/a'})")
    for m in snap.storage:
        lines.append(f"Storage: {m.mount_point} ({m.fstype}) {_gib(m.used_bytes)} / {_gib(m.total_bytes)}")

    output = "\n".join(lines) + "\n"
    return anonymize_text(output, hostname=snapshot.general.hostname) if anonymize else output
