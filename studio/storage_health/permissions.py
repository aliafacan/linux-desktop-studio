"""Keep storage operations bound to a physical kernel block device."""

from pathlib import Path
import re
import stat

_DEVICE_NAME = re.compile(r"(?:sd[a-z]+|hd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)")


def physical_name(name: str) -> bool:
    return _DEVICE_NAME.fullmatch(name) is not None


def device_number(path: str) -> int | None:
    node = Path(path)
    if node.parent != Path("/dev") or not physical_name(node.name):
        return None
    try:
        info = node.lstat()
    except OSError:
        return None
    if stat.S_ISBLK(info.st_mode):
        return info.st_rdev
    return None
