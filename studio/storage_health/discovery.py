"""Discover physical disks and follow their partition and mapped-volume trees."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from studio.core.commands import run_command
from .models import PhysicalDevice, StorageVolume
from .permissions import physical_name


def stable_identity(item):
    serial = str(item.get("serial") or "").strip()
    wwn = str(item.get("wwn") or "").strip()
    model = str(item.get("model") or "").strip()
    seed = f"wwn:{wwn}" if wwn else f"serial:{model}:{serial}" if serial else f"session:{item.get('name')}:{model}"
    return hashlib.sha256(seed.encode()).hexdigest()[:24]


def _bytes(value):
    return value if type(value) is int and value >= 0 else None


def _volumes(item):
    for child in item.get("children") or ():
        if not isinstance(child, dict):
            continue
        yield child
        yield from _volumes(child)


def _mounts(item):
    mounts = item.get("mountpoints") or [item.get("mountpoint")]
    return tuple(mount for mount in mounts if isinstance(mount, str)) if isinstance(mounts, list) else ()


def parse_lsblk(payload):
    try:
        data = json.loads(payload) if isinstance(payload, str) else payload
    except (TypeError, ValueError):
        return []
    result = []
    for item in (data.get("blockdevices") or ()) if isinstance(data, dict) else ():
        if not isinstance(item, dict) or item.get("type") != "disk":
            continue
        name = str(item.get("name") or "")
        path = item.get("path") or f"/dev/{name}"
        if not physical_name(name) or path != f"/dev/{name}":
            continue
        transport = str(item.get("tran") or "")
        rotation = item.get("rota")
        kind = (
            "nvme" if name.startswith("nvme") else "emmc" if name.startswith("mmc")
            else "hdd" if rotation in (True, 1) else "ssd" if rotation in (False, 0) else "ata"
        )
        volumes = tuple(
            StorageVolume(
                str(volume.get("path") or ""), str(volume.get("type") or ""),
                str(volume.get("fstype") or ""), _mounts(volume),
                _bytes(volume.get("size")), _bytes(volume.get("fsused")), _bytes(volume.get("fsavail")),
            )
            for volume in (item, *_volumes(item))
            if volume is not item or _mounts(volume)
        )
        mounts = tuple(dict.fromkeys(mount for volume in volumes for mount in volume.mountpoints))
        result.append(PhysicalDevice(
            identity=stable_identity(item), path=path, name=name,
            model=str(item.get("model") or "").strip(), vendor=str(item.get("vendor") or "").strip(),
            serial=str(item["serial"]).strip() if item.get("serial") else None,
            size_bytes=_bytes(item.get("size")) or 0, kind=kind, transport=transport,
            firmware=str(item.get("rev") or "").strip(), removable=bool(item.get("rm") or transport == "usb"),
            partitions=tuple(volume.path for volume in volumes if volume.kind == "part"),
            mountpoints=mounts, filesystems=tuple(dict.fromkeys(volume.filesystem for volume in volumes if volume.filesystem)),
            system_disk="/" in mounts, volumes=volumes,
            persistent_identity=bool(item.get("serial") or item.get("wwn")),
        ))
    return result


def discover(runner=run_command):
    columns = "NAME,PATH,TYPE,SIZE,MODEL,VENDOR,SERIAL,WWN,TRAN,REV,RM,ROTA,MOUNTPOINTS,FSTYPE,FSUSED,FSAVAIL"
    result = runner(["lsblk", "--json", "--bytes", "--output", columns], timeout=8, redact_output=False)
    disks = parse_lsblk(result.stdout) if result.ok else []
    return [
        disk for disk in disks
        if not str(Path(f"/sys/class/block/{disk.name}").resolve()).startswith("/sys/devices/virtual/")
    ]
