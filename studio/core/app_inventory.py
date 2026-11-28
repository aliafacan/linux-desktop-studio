"""Read-only application inventory, SourceDock schema:1 export, and CLI bridge."""

from __future__ import annotations

from configparser import ConfigParser
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

from applications import (
    DESKTOP_DIRS,
    ApplicationIssue,
    ApplicationRegistry,
    ApplicationSnapshot,
    UnifiedApplication,
)


def detect_distro_info() -> tuple[str, str]:
    """Read distro id from /etc/os-release and infer native manager."""
    distro_id = "linux"
    os_release = Path("/etc/os-release")
    if os_release.is_file():
        try:
            for line in os_release.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("ID="):
                    distro_id = line.split("=", 1)[1].strip().strip('"').lower()
                    break
        except OSError:
            pass
    native = "apt" if shutil.which("apt-get") else "unknown"
    return distro_id, native


def install_scope(app: UnifiedApplication) -> str:
    """Return 'user' if installed under $HOME, otherwise 'system'."""
    home = str(Path.home())
    for candidate in (app.desktop_file, app.install_path, app.executable):
        if candidate and candidate.startswith(home):
            return "user"
    return "system"


def find_sourcedock_command() -> list[str] | None:
    """Detect SourceDock across native/DEB, Flatpak, or Flatpak host bridge."""
    found = shutil.which("sourcedock")
    if found:
        return [found]
    fallback = Path("/usr/bin/sourcedock")
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return [str(fallback)]

    has_host_spawn = shutil.which("flatpak-spawn") is not None
    if has_host_spawn:
        res = subprocess.run(
            ["flatpak-spawn", "--host", "sh", "-lc", "command -v sourcedock"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return ["flatpak-spawn", "--host", res.stdout.strip()]

    if shutil.which("flatpak"):
        res = subprocess.run(
            ["flatpak", "info", "dev.aliafacan.sourcedock"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0:
            return ["flatpak", "run", "dev.aliafacan.sourcedock"]
    return None


def find_sourcedock_binary() -> str | None:
    """Return path to SourceDock CLI if installed."""
    cmd = find_sourcedock_command()
    return cmd[0] if cmd else None


def desktop_id_for_app(app: UnifiedApplication) -> str:
    """Resolve the desktop ID or package identifier for SourceDock --details."""
    if app.desktop_file:
        return Path(app.desktop_file).name
    return app.package_name or app.id


def open_in_sourcedock_details(app: UnifiedApplication) -> bool:
    """Launch SourceDock --details <DESKTOP_ID> if installed."""
    cmd = find_sourcedock_command()
    if not cmd:
        return False
    target = desktop_id_for_app(app)
    if not target:
        return False
    subprocess.Popen(
        [*cmd, "--details", target],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def open_sourcedock_updates() -> bool:
    """Launch SourceDock --updates if installed."""
    cmd = find_sourcedock_command()
    if not cmd:
        return False
    subprocess.Popen(
        [*cmd, "--updates"],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def restore_app_list_in_sourcedock(inventory_json_path: Path) -> bool:
    """Hand off a schema:1 application inventory file to SourceDock --restore-app-list."""
    cmd = find_sourcedock_command()
    if not cmd or not inventory_json_path.is_file():
        return False
    subprocess.Popen(
        [*cmd, "--restore-app-list", str(inventory_json_path)],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def export_inventory_json(
    applications: list[UnifiedApplication],
    *,
    autostart_desktop_names: set[str] | None = None,
) -> str:
    """Export installed applications in SourceDock schema:1 compatible JSON."""
    distro_id, native_manager = detect_distro_info()
    autostart_names = autostart_desktop_names or set()
    records = []
    for app in applications:
        desktop_name = Path(app.desktop_file).name if app.desktop_file else ""
        records.append(
            {
                "name": app.name,
                "source": app.source,
                "package": app.package_name or app.id,
                "version": app.version,
                "origin": "",
                "scope": install_scope(app),
                "desktop_file": app.desktop_file,
                "autostart": bool(desktop_name and desktop_name in autostart_names),
            }
        )
    return json.dumps(
        {
            "schema": 1,
            "distro": distro_id,
            "native_manager": native_manager,
            "applications": records,
        },
        ensure_ascii=False,
        indent=2,
    )


def detect_broken_desktop_entries(directories: list[str] | None = None) -> list[ApplicationIssue]:
    """Scan desktop entry directories for broken symlinks or missing Exec binaries."""
    issues: list[ApplicationIssue] = []
    for directory in directories or DESKTOP_DIRS:
        root = Path(directory).expanduser()
        if not root.is_dir():
            continue
        for item in sorted(root.glob("*.desktop")):
            if item.is_symlink() and not item.exists():
                issues.append(
                    ApplicationIssue(
                        kind="broken_symlink",
                        title=item.name,
                        detail=f"Broken symbolic link: {item}",
                        path=str(item),
                    )
                )
                continue
            parser = ConfigParser(interpolation=None)
            parser.optionxform = str
            try:
                parser.read(item, encoding="utf-8")
            except Exception as exc:
                issues.append(
                    ApplicationIssue(
                        kind="invalid_desktop_file",
                        title=item.name,
                        detail=str(exc),
                        path=str(item),
                    )
                )
                continue
            if "Desktop Entry" not in parser:
                continue
            section = parser["Desktop Entry"]
            if section.get("Hidden", "").lower() == "true":
                continue
            exec_raw = section.get("Exec", "").strip()
            if not exec_raw:
                continue
            try:
                parts = shlex.split(exec_raw)
            except ValueError:
                parts = exec_raw.split()
            if not parts:
                continue
            binary = parts[0]
            if binary in {"env", "sh", "bash", "flatpak", "snap"}:
                continue
            exists = Path(binary).is_file() if os.path.isabs(binary) else shutil.which(binary) is not None
            if not exists:
                issues.append(
                    ApplicationIssue(
                        kind="missing_executable",
                        title=section.get("Name", item.stem),
                        detail=f"Executable not found: {binary}",
                        path=str(item),
                    )
                )
    return issues


@dataclass
class AppInventoryService:
    """Coordinates read-only application inventory loading."""

    registry: ApplicationRegistry

    def __init__(self, registry: ApplicationRegistry | None = None):
        self.registry = registry or ApplicationRegistry()

    def load_snapshot(self) -> ApplicationSnapshot:
        snap = self.registry.load_applications(include_updates=False)
        broken = detect_broken_desktop_entries()
        combined_issues = list(snap.issues) + broken
        return ApplicationSnapshot(
            applications=snap.applications,
            issues=combined_issues,
            provider_errors=snap.provider_errors,
        )
