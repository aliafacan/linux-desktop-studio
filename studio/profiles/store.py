"""Local storage for .zdsprofile archives."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
import os
from pathlib import Path
import re

from studio.profiles.archive import read_profile_archive, write_profile_archive
from studio.profiles.models import ProfileBundle


def default_profiles_dir() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "zorin-desktop-studio" / "profiles"


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")
    return cleaned[:48] or f"profile-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


class ProfileStore:
    """Manages saved .zdsprofile files in the user data directory."""

    def __init__(self, profiles_dir: Path | None = None):
        self.profiles_dir = profiles_dir or default_profiles_dir()

    def _path_for_id(self, profile_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", profile_id):
            raise ValueError(f"Invalid profile_id: {profile_id}")
        return self.profiles_dir / f"{profile_id}.zdsprofile"

    def list_profiles(self) -> list[ProfileBundle]:
        if not self.profiles_dir.is_dir():
            return []
        bundles: list[ProfileBundle] = []
        for path in sorted(self.profiles_dir.glob("*.zdsprofile")):
            try:
                bundles.append(read_profile_archive(path))
            except Exception:
                continue
        bundles.sort(key=lambda b: b.manifest.updated_at or b.manifest.created_at, reverse=True)
        return bundles

    def save_profile(self, bundle: ProfileBundle) -> Path:
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        target = self._path_for_id(bundle.manifest.profile_id)
        write_profile_archive(bundle, target)
        return target

    def load_profile(self, profile_id: str) -> ProfileBundle:
        return read_profile_archive(self._path_for_id(profile_id))

    def import_profile_file(self, source_path: Path) -> ProfileBundle:
        """Passively validate and import a .zdsprofile file without applying any setting."""
        bundle = read_profile_archive(source_path)
        pid = bundle.manifest.profile_id
        candidate = pid
        counter = 2
        while self._path_for_id(candidate).exists():
            candidate = f"{pid}-{counter}"
            counter += 1
        if candidate != pid:
            bundle = ProfileBundle(
                manifest=replace(bundle.manifest, profile_id=candidate),
                components=bundle.components,
                warnings=bundle.warnings,
            )
        self.save_profile(bundle)
        return bundle

    def export_profile_file(self, profile_id: str, dest_path: Path) -> Path:
        bundle = self.load_profile(profile_id)
        write_profile_archive(bundle, dest_path)
        return dest_path

    def rename_profile(self, profile_id: str, new_name: str) -> ProfileBundle:
        bundle = self.load_profile(profile_id)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated = ProfileBundle(
            manifest=replace(bundle.manifest, name=new_name.strip() or bundle.manifest.name, updated_at=now),
            components=bundle.components,
        )
        self.save_profile(updated)
        return updated

    def duplicate_profile(self, profile_id: str, new_name: str) -> ProfileBundle:
        bundle = self.load_profile(profile_id)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        base_id = _slugify(new_name)
        candidate = base_id
        counter = 2
        while self._path_for_id(candidate).exists():
            candidate = f"{base_id}-{counter}"
            counter += 1
        dup = ProfileBundle(
            manifest=replace(
                bundle.manifest,
                profile_id=candidate,
                name=new_name.strip() or f"{bundle.manifest.name} (Copy)",
                created_at=now,
                updated_at=now,
            ),
            components=bundle.components,
        )
        self.save_profile(dup)
        return dup

    def delete_profile(self, profile_id: str) -> None:
        target = self._path_for_id(profile_id)
        if target.exists() and not target.is_symlink():
            target.unlink(missing_ok=True)
