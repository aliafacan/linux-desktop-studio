"""Safe .zdsprofile ZIP+JSON archive reader and writer."""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile
import zipfile

from studio.profiles.models import ProfileBundle, ProfileManifest
from studio.profiles.schema import (
    COMPONENT_SCHEMAS,
    ProfileSchemaError,
    validate_component_payload,
    validate_manifest_dict,
)

MAX_ARCHIVE_MEMBERS = 64
MAX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100
ALLOWED_ARCHIVE_FILES = {"manifest.json", "checksums.json", *COMPONENT_SCHEMAS.keys()}


class ProfileArchiveError(ValueError):
    """Raised when a .zdsprofile archive fails security or integrity validation."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_member_name(name: str) -> str:
    pure = PurePosixPath(name)
    if (
        pure.is_absolute()
        or ".." in pure.parts
        or "\\" in name
        or (pure.parts and ":" in pure.parts[0])
        or name not in ALLOWED_ARCHIVE_FILES
    ):
        raise ProfileArchiveError(f"Disallowed or unsafe archive member: {name}")
    return name


def write_profile_archive(bundle: ProfileBundle, dest_path: Path) -> None:
    """Write a ProfileBundle atomically to a .zdsprofile ZIP archive."""
    if dest_path.is_symlink():
        raise ProfileArchiveError(f"Refusing to write to symbolic link: {dest_path}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    component_bytes: dict[str, bytes] = {}
    checksums: dict[str, str] = {}
    for comp_name, payload in sorted(bundle.components.items()):
        validate_component_payload(comp_name, payload)
        raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        component_bytes[comp_name] = raw
        checksums[comp_name] = _sha256_bytes(raw)

    manifest_dict = asdict(bundle.manifest)
    manifest_dict["selected_components"] = list(bundle.manifest.selected_components)
    manifest_dict["integrity"] = dict(checksums)
    validate_manifest_dict(manifest_dict)

    manifest_raw = (json.dumps(manifest_dict, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    checksums_raw = (json.dumps(checksums, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=dest_path.parent,
            prefix=f".{dest_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", manifest_raw)
            zf.writestr("checksums.json", checksums_raw)
            for comp_name, raw in component_bytes.items():
                zf.writestr(comp_name, raw)
        os.chmod(tmp_path, 0o600)
        tmp_path.replace(dest_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def read_profile_archive(archive_path: Path) -> ProfileBundle:
    """Safely validate and read a .zdsprofile archive without executing anything."""
    if not archive_path.is_file():
        raise ProfileArchiveError(f"Profile archive not found: {archive_path}")
    if archive_path.is_symlink():
        raise ProfileArchiveError("Symbolic link profile archives are not allowed.")
    if not zipfile.is_zipfile(archive_path):
        raise ProfileArchiveError("Invalid .zdsprofile archive format.")

    total_bytes = 0
    seen_names: set[str] = set()
    member_payloads: dict[str, bytes] = {}

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ARCHIVE_MEMBERS:
                raise ProfileArchiveError("Archive exceeds maximum member count.")
            for info in infos:
                name = _validate_member_name(info.filename)
                if name in seen_names:
                    raise ProfileArchiveError(f"Duplicate archive member: {name}")
                seen_names.add(name)

                mode = info.external_attr >> 16
                kind = stat.S_IFMT(mode)
                if kind not in (0, stat.S_IFREG):
                    raise ProfileArchiveError(f"Links or special files not allowed in archive: {name}")
                if info.file_size < 0 or info.file_size > MAX_MEMBER_BYTES:
                    raise ProfileArchiveError(f"Archive member exceeds size limit: {name}")
                total_bytes += info.file_size
                if total_bytes > MAX_TOTAL_BYTES:
                    raise ProfileArchiveError("Archive total uncompressed size exceeds limit.")
                if (
                    info.file_size > 1024 * 1024
                    and info.file_size / max(1, info.compress_size) > MAX_COMPRESSION_RATIO
                ):
                    raise ProfileArchiveError("Archive compression ratio exceeds safety limit.")

                with zf.open(info, "r") as stream:
                    data = stream.read(MAX_MEMBER_BYTES + 1)
                if len(data) > MAX_MEMBER_BYTES:
                    raise ProfileArchiveError(f"Archive member stream exceeded limit: {name}")
                member_payloads[name] = data
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise ProfileArchiveError(f"Failed to read archive: {exc}") from exc

    if "manifest.json" not in member_payloads or "checksums.json" not in member_payloads:
        raise ProfileArchiveError("Archive missing manifest.json or checksums.json.")

    try:
        manifest_raw = json.loads(member_payloads["manifest.json"].decode("utf-8"))
        checksums_raw = json.loads(member_payloads["checksums.json"].decode("utf-8"))
        validate_manifest_dict(manifest_raw)
    except (UnicodeDecodeError, ValueError, ProfileSchemaError) as exc:
        raise ProfileArchiveError(f"Invalid manifest or checksums JSON: {exc}") from exc

    if not isinstance(checksums_raw, dict):
        raise ProfileArchiveError("checksums.json must be a JSON object.")

    components: dict[str, dict] = {}
    for comp_name in manifest_raw["selected_components"]:
        if comp_name not in member_payloads:
            raise ProfileArchiveError(f"Selected component missing from archive: {comp_name}")
        raw_bytes = member_payloads[comp_name]
        expected_hash = checksums_raw.get(comp_name)
        if not expected_hash or _sha256_bytes(raw_bytes) != expected_hash:
            raise ProfileArchiveError(f"Checksum mismatch for component: {comp_name}")
        try:
            comp_obj = json.loads(raw_bytes.decode("utf-8"))
            validate_component_payload(comp_name, comp_obj)
        except (UnicodeDecodeError, ValueError, ProfileSchemaError) as exc:
            raise ProfileArchiveError(f"Invalid component {comp_name}: {exc}") from exc
        components[comp_name] = comp_obj

    manifest = ProfileManifest(
        profile_id=str(manifest_raw["profile_id"]),
        name=str(manifest_raw["name"]),
        description=str(manifest_raw.get("description", "")),
        icon=str(manifest_raw.get("icon", "folder-saved-search-symbolic")),
        created_at=str(manifest_raw.get("created_at", "")),
        updated_at=str(manifest_raw.get("updated_at", "")),
        schema_version=int(manifest_raw["schema_version"]),
        app_version=str(manifest_raw.get("app_version", "")),
        source_distro=str(manifest_raw.get("source_distro", "")),
        desktop_env=str(manifest_raw.get("desktop_env", "")),
        gnome_version=str(manifest_raw.get("gnome_version", "")),
        selected_components=tuple(manifest_raw["selected_components"]),
        component_schemas={str(k): int(v) for k, v in manifest_raw.get("component_schemas", {}).items()},
        integrity={str(k): str(v) for k, v in checksums_raw.items()},
    )
    return ProfileBundle(manifest=manifest, components=components)
