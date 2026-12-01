"""Advanced hibernation configuration (Swap, GRUB, initramfs) with mandatory backups & rollback."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from studio.core.atomic_io import atomic_write_json

DEFAULT_POWER_BACKUP_DIR = Path.home() / ".local" / "share" / "zorin-desktop-studio" / "power-backups"
_UUID_RE = re.compile(r"^[A-Za-z0-9-]+$")


@dataclass(frozen=True)
class PowerBackupRecord:
    backup_id: str
    created_at: str
    backed_up_files: dict[str, str]  # original_path -> backup_file_path
    created_files: list[str]


class PowerBackupStore:
    """Stores timestamped backups of GRUB, fstab, and initramfs resume files."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or DEFAULT_POWER_BACKUP_DIR

    def create_backup(
        self,
        paths: list[Path],
        *,
        created_files: list[Path] | None = None,
    ) -> PowerBackupRecord:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        bdir = self.base_dir / stamp
        bdir.mkdir(parents=True, exist_ok=True)
        mapping: dict[str, str] = {}
        for idx, src in enumerate(paths):
            if src.is_file():
                dst = bdir / f"{idx}_{src.name}"
                shutil.copy2(src, dst)
                mapping[str(src)] = str(dst)
        rec = PowerBackupRecord(
            backup_id=stamp,
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            backed_up_files=mapping,
            created_files=[str(p) for p in (created_files or [])],
        )
        atomic_write_json(bdir / "manifest.json", asdict(rec), mode=0o600)
        return rec

    def list_backups(self) -> list[PowerBackupRecord]:
        if not self.base_dir.is_dir():
            return []
        out: list[PowerBackupRecord] = []
        for sub in sorted(self.base_dir.iterdir(), reverse=True):
            mf = sub / "manifest.json"
            if not mf.is_file():
                continue
            try:
                raw = json.loads(mf.read_text(encoding="utf-8"))
                out.append(
                    PowerBackupRecord(
                        backup_id=str(raw["backup_id"]),
                        created_at=str(raw["created_at"]),
                        backed_up_files=dict(raw.get("backed_up_files", {})),
                        created_files=list(raw.get("created_files", [])),
                    )
                )
            except Exception:
                continue
        return out


def plan_grub_resume_update(
    grub_text: str,
    resume_uuid: str,
    resume_offset: int | None = None,
) -> str:
    """Safely add or update resume=UUID=... (and resume_offset=...) in GRUB_CMDLINE_LINUX_DEFAULT."""
    if not _UUID_RE.match(resume_uuid.strip()):
        raise ValueError(f"Invalid resume UUID: {resume_uuid!r}")
    if resume_offset is not None and resume_offset < 0:
        raise ValueError("resume_offset must be non-negative")

    lines = grub_text.splitlines()
    found = False
    out_lines: list[str] = []
    for line in lines:
        m = re.match(r'^(\s*GRUB_CMDLINE_LINUX_DEFAULT=)(["\'])(.*)\2\s*$', line)
        if m:
            found = True
            prefix, quote, body = m.group(1), m.group(2), m.group(3)
            tokens = [
                tok
                for tok in body.split()
                if not tok.startswith("resume=") and not tok.startswith("resume_offset=")
            ]
            tokens.append(f"resume=UUID={resume_uuid.strip()}")
            if resume_offset is not None:
                tokens.append(f"resume_offset={resume_offset}")
            out_lines.append(f"{prefix}{quote}{' '.join(tokens)}{quote}")
        else:
            out_lines.append(line)
    if not found:
        extra = f"resume=UUID={resume_uuid.strip()}"
        if resume_offset is not None:
            extra += f" resume_offset={resume_offset}"
        out_lines.append(f'GRUB_CMDLINE_LINUX_DEFAULT="{extra}"')
    return "\n".join(out_lines) + "\n"


def build_swapfile_plan(size_gib: int, swap_path: str = "/swapfile") -> list[list[str]]:
    """Return explicit command plan for creating a swapfile (never auto-executed)."""
    if size_gib < 1 or size_gib > 256:
        raise ValueError("Swap size must be between 1 and 256 GiB")
    if not swap_path.startswith("/") or ".." in Path(swap_path).parts:
        raise ValueError(f"Invalid swap path: {swap_path!r}")
    return [
        ["fallocate", "-l", f"{size_gib}G", swap_path],
        ["chmod", "600", swap_path],
        ["mkswap", swap_path],
        ["swapon", swap_path],
    ]


PRIVILEGED_GRUB_WRITE_ENABLED = False

ALLOWED_SYSTEM_TARGETS: frozenset[str] = frozenset(
    {
        "/etc/default/grub",
        "/etc/initramfs-tools/conf.d/resume",
    }
)


def _validate_target_path(path_str: str, allowed_targets: frozenset[str]) -> str:
    resolved = str(Path(path_str).resolve())
    if resolved not in allowed_targets:
        raise ValueError(f"Refusing privileged operation on disallowed target path: {path_str}")
    return resolved


def _validate_backup_source(bak_str: str, store: PowerBackupStore) -> Path:
    base_resolved = store.base_dir.resolve()
    bak_raw = Path(bak_str)
    if bak_raw.is_symlink():
        raise ValueError(f"Refusing symlink backup source: {bak_str}")
    bak_resolved = bak_raw.resolve()
    if not bak_resolved.is_relative_to(base_resolved) or not bak_resolved.is_file():
        raise ValueError(f"Refusing untrusted backup source outside store: {bak_str}")
    return bak_resolved


def apply_grub_and_initramfs(
    resume_uuid: str,
    resume_offset: int | None = None,
    *,
    grub_path: Path = Path("/etc/default/grub"),
    initramfs_resume_path: Path = Path("/etc/initramfs-tools/conf.d/resume"),
    backup_store: PowerBackupStore | None = None,
    allow_unverified_write: bool = False,
) -> tuple[bool, str]:
    """Backup GRUB/initramfs files, write resume parameters, and run update-grub + update-initramfs."""
    if not (PRIVILEGED_GRUB_WRITE_ENABLED or allow_unverified_write):
        return False, "Privileged GRUB/initramfs writes are disabled in this release candidate."
    if not shutil.which("pkexec"):
        return False, "pkexec command not found"
    store = backup_store or PowerBackupStore()
    created = [] if initramfs_resume_path.exists() else [initramfs_resume_path]
    store.create_backup([grub_path, initramfs_resume_path], created_files=created)

    orig_grub = grub_path.read_text(encoding="utf-8") if grub_path.is_file() else ""
    new_grub = plan_grub_resume_update(orig_grub, resume_uuid, resume_offset=resume_offset)
    initramfs_text = f"RESUME=UUID={resume_uuid.strip()}\n"
    if resume_offset is not None:
        initramfs_text += f"RESUME_OFFSET={resume_offset}\n"

    with tempfile.NamedTemporaryFile("w", suffix=".grub", delete=False, encoding="utf-8") as f1:
        f1.write(new_grub)
        tmp_grub = Path(f1.name)
    with tempfile.NamedTemporaryFile("w", suffix=".resume", delete=False, encoding="utf-8") as f2:
        f2.write(initramfs_text)
        tmp_res = Path(f2.name)

    allowed = ALLOWED_SYSTEM_TARGETS | frozenset(
        {str(grub_path.resolve()), str(initramfs_resume_path.resolve())}
    )
    try:
        for cmd in (
            ["pkexec", "install", "-m", "0644", str(tmp_grub), str(grub_path)],
            ["pkexec", "install", "-m", "0644", str(tmp_res), str(initramfs_resume_path)],
            ["pkexec", "update-grub"],
            ["pkexec", "update-initramfs", "-u"],
        ):
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
            if res.returncode != 0:
                err_msg = (res.stderr or res.stdout or f"{cmd[1]} failed").strip()
                rb_ok, rb_msg = rollback_latest_backup(
                    backup_store=store,
                    allowed_targets=allowed,
                    allow_unverified_write=allow_unverified_write,
                )
                rb_note = f"auto-rollback succeeded: {rb_msg}" if rb_ok else f"auto-rollback failed: {rb_msg}"
                return False, f"{err_msg} ({rb_note})"
        return True, "GRUB and initramfs updated with backup saved."
    finally:
        tmp_grub.unlink(missing_ok=True)
        tmp_res.unlink(missing_ok=True)


def rollback_latest_backup(
    backup_store: PowerBackupStore | None = None,
    *,
    allowed_targets: frozenset[str] = ALLOWED_SYSTEM_TARGETS,
    allow_unverified_write: bool = False,
) -> tuple[bool, str]:
    """Restore the most recent GRUB/initramfs backup via pkexec after strict path validation."""
    if not (PRIVILEGED_GRUB_WRITE_ENABLED or allow_unverified_write):
        return False, "Privileged GRUB/initramfs rollback is disabled in this release candidate."
    store = backup_store or PowerBackupStore()
    backups = store.list_backups()
    if not backups:
        return False, "No power configuration backups found."
    latest = backups[0]
    if not shutil.which("pkexec"):
        return False, "pkexec command not found"

    validated_restores: list[tuple[str, str]] = []
    validated_removals: list[str] = []
    try:
        for orig_str, bak_str in latest.backed_up_files.items():
            target = _validate_target_path(orig_str, allowed_targets)
            bak_path = _validate_backup_source(bak_str, store)
            validated_restores.append((str(bak_path), target))
        for created_str in latest.created_files:
            validated_removals.append(_validate_target_path(created_str, allowed_targets))
    except ValueError as exc:
        return False, str(exc)

    for bak_str, orig_str in validated_restores:
        res = subprocess.run(
            ["pkexec", "install", "-m", "0644", bak_str, orig_str],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if res.returncode != 0:
            return False, (res.stderr or res.stdout or "Restore failed").strip()
    for created_str in validated_removals:
        subprocess.run(["pkexec", "rm", "-f", created_str], capture_output=True, text=True, timeout=60, check=False)

    for cmd in (["pkexec", "update-grub"], ["pkexec", "update-initramfs", "-u"]):
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
        if res.returncode != 0:
            return False, (res.stderr or res.stdout or f"{cmd[1]} failed").strip()
    return True, f"Restored backup {latest.backup_id}"
