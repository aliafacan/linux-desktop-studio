"""Fault-injection tests for GNOME extension atomic install, locks, redirects, and version checks."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request
import zipfile

import pytest

from studio.extensions.manager import (
    _ExtensionInstallLock,
    _HttpsOnlyRedirectHandler,
    _read_limited_bytes,
    install_extension_archive,
    shell_major_matches,
)


def _make_zip(path: Path, uuid: str, shell_versions: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"uuid": uuid, "shell-version": shell_versions}))
        zf.writestr("extension.js", "// new")


def test_atomic_extension_install_rolls_back_on_swap_failure(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "exts"
    dest = target / "demo@ext"
    dest.mkdir(parents=True)
    (dest / "marker.txt").write_text("old-version", encoding="utf-8")

    zpath = tmp_path / "ext.zip"
    _make_zip(zpath, "demo@ext", ["46"])

    orig_rename = Path.rename

    def fail_staging_rename(self: Path, dst: Path):
        if ".staging" in self.name:
            raise OSError("simulated atomic swap failure")
        return orig_rename(self, dst)

    monkeypatch.setattr(Path, "rename", fail_staging_rename)
    with pytest.raises(OSError, match="simulated atomic swap failure"):
        install_extension_archive(zpath, "demo@ext", target_dir=target, expected_shell_version="46.0")

    # Previous version must be fully restored!
    assert (dest / "marker.txt").read_text(encoding="utf-8") == "old-version"


def test_concurrent_extension_install_blocked(tmp_path: Path) -> None:
    target = tmp_path / "exts"
    zpath = tmp_path / "ext.zip"
    _make_zip(zpath, "demo@ext", ["46"])

    lock = _ExtensionInstallLock(target, "demo@ext")
    assert lock.acquire()
    try:
        with pytest.raises(RuntimeError, match="Concurrent installation"):
            install_extension_archive(zpath, "demo@ext", target_dir=target, expected_shell_version="46.0")
    finally:
        lock.release()


def test_redirect_validation_size_limit_and_unknown_gnome_version() -> None:
    handler = _HttpsOnlyRedirectHandler()
    req = Request("https://extensions.gnome.org/extension-info/")
    with pytest.raises(ValueError, match="untrusted redirect"):
        handler.redirect_request(req, None, 302, "Found", {}, "http://extensions.gnome.org/evil")
    with pytest.raises(ValueError, match="untrusted redirect"):
        handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example.com/pkg.zip")

    class _FakeResp:
        def __init__(self, data: bytes):
            self.data = data
            self.pos = 0

        def read(self, n: int) -> bytes:
            chunk = self.data[self.pos : self.pos + n]
            self.pos += len(chunk)
            return chunk

    with pytest.raises(ValueError, match="exceeds maximum size"):
        _read_limited_bytes(_FakeResp(b"x" * 20), 10)

    assert shell_major_matches(["46"], None) is False
    assert shell_major_matches([], "46.0") is False
    assert shell_major_matches(["46"], "46.1") is True
