"""Target system compatibility check for imported/saved profiles."""

from __future__ import annotations

from dataclasses import dataclass
import os

from studio.core.app_inventory import detect_distro_info, find_sourcedock_binary
from studio.profiles.models import ProfileBundle
from studio.profiles.providers.extensions import _detect_gnome_shell_version
from studio.profiles.schema import PROFILE_SCHEMA_VERSION


@dataclass(frozen=True)
class CompatibilityReport:
    compatible: bool
    warnings: tuple[str, ...]
    sourcedock_available: bool
    target_distro: str
    target_gnome_version: str


def check_profile_compatibility(bundle: ProfileBundle) -> CompatibilityReport:
    warnings: list[str] = []
    target_distro, _ = detect_distro_info()
    target_gnome = _detect_gnome_shell_version()
    target_de = os.environ.get("XDG_CURRENT_DESKTOP", "")

    if bundle.manifest.schema_version != PROFILE_SCHEMA_VERSION:
        warnings.append(f"Schema mismatch: profile={bundle.manifest.schema_version}, expected={PROFILE_SCHEMA_VERSION}")
        return CompatibilityReport(
            compatible=False,
            warnings=tuple(warnings),
            sourcedock_available=bool(find_sourcedock_binary()),
            target_distro=target_distro,
            target_gnome_version=target_gnome,
        )

    if bundle.manifest.source_distro and bundle.manifest.source_distro != target_distro:
        warnings.append(
            f"Distro differs: profile={bundle.manifest.source_distro}, target={target_distro}. Native packages will not be assumed compatible."
        )
    if bundle.manifest.gnome_version and target_gnome:
        src_major = bundle.manifest.gnome_version.split(".")[0]
        tgt_major = target_gnome.split(".")[0]
        if src_major != tgt_major:
            warnings.append(
                f"GNOME major version differs: profile={bundle.manifest.gnome_version}, target={target_gnome}."
            )
    if bundle.manifest.desktop_env and target_de and "gnome" not in target_de.lower() and "zorin" not in target_de.lower():
        warnings.append(f"Desktop environment differs: profile={bundle.manifest.desktop_env}, target={target_de}.")

    return CompatibilityReport(
        compatible=True,
        warnings=tuple(warnings),
        sourcedock_available=bool(find_sourcedock_binary()),
        target_distro=target_distro,
        target_gnome_version=target_gnome,
    )
