"""Tests for Power Management & Hibernation module."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import pytest

from studio.power.advanced_config import (
    PowerBackupStore,
    build_swapfile_plan,
    plan_grub_resume_update,
)
from studio.power.extension_manager import (
    ExtensionStatus,
    HIBERNATE_EXT_UUID,
    get_extension_status,
    install_extension_from_zip,
)
from studio.power.polkit_manager import PolkitRuleStatus, build_polkit_rule
from studio.power.readiness import (
    NvidiaPowerInfo,
    PowerCapabilities,
    PowerReadinessReport,
    SecureBootInfo,
    query_logind_capabilities,
    read_kernel_resume_info,
    read_memory_swap_info,
    trigger_power_action,
)
from studio.ui.pages.power_page import PowerPageController, localize_dbus_capability


def test_memory_swap_and_kernel_resume_parsers(tmp_path: Path) -> None:
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       16384000 kB\nSwapTotal:      16777216 kB\nSwapFree:       16777216 kB\n")
    swaps = tmp_path / "swaps"
    swaps.write_text("Filename\tType\tSize\n/swapfile\tfile\t16777216\n")
    info = read_memory_swap_info(meminfo, swaps)
    assert info.sufficient_for_hibernate
    assert not info.zram_only

    swaps.write_text("Filename\tType\tSize\n/dev/zram0\tpartition\t8388608\n")
    zinfo = read_memory_swap_info(meminfo, swaps)
    assert zinfo.zram_only
    assert not zinfo.sufficient_for_hibernate

    cmdline = tmp_path / "cmdline"
    cmdline.write_text("BOOT_IMAGE=/vmlinuz quiet splash resume=UUID=abc-123 resume_offset=4096")
    state = tmp_path / "state"
    state.write_text("freeze mem disk")
    disk = tmp_path / "disk"
    disk.write_text("[platform] shutdown reboot")
    kr = read_kernel_resume_info(cmdline, state, disk)
    assert kr.has_resume_param
    assert kr.resume_target == "UUID=abc-123"
    assert kr.resume_offset == "4096"
    assert "disk" in kr.sleep_states


def test_dbus_logind_capabilities_and_action_guard() -> None:
    fake_out = SimpleNamespace(returncode=0, stdout="('yes',)\n", stderr="")
    with patch("studio.power.readiness.shutil.which", return_value="/usr/bin/gdbus"):
        with patch("studio.power.readiness.subprocess.run", return_value=fake_out):
            caps = query_logind_capabilities()
            assert caps.can_hibernate == "yes"
            assert caps.can_hybrid_sleep == "yes"

    with pytest.raises(ValueError):
        trigger_power_action("reboot")


def test_extension_zip_security_and_compatibility(tmp_path: Path) -> None:
    # Reject traversal zip
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.txt", "x")
    with pytest.raises(ValueError):
        install_extension_from_zip(bad_zip, target_dir=tmp_path / "ext")

    # Valid zip install & version compatibility check
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"uuid": HIBERNATE_EXT_UUID, "version": 42, "shell-version": ["46"]}))
        zf.writestr("extension.js", "// gpl-2.0\n")
    ext_root = tmp_path / "ext"
    dest = install_extension_from_zip(good_zip, target_dir=ext_root)
    assert (dest / "metadata.json").is_file()

    with patch("studio.power.extension_manager.shutil.which", return_value=None):
        st_ok = get_extension_status(user_dir=ext_root, system_dir=tmp_path / "sys", gnome_version="46.2")
        assert st_ok.installed and st_ok.compatible and st_ok.installed_version == "42"
        st_bad = get_extension_status(user_dir=ext_root, system_dir=tmp_path / "sys", gnome_version="44.0")
        assert st_bad.installed and not st_bad.compatible


def test_polkit_rule_builder_and_grub_backup(tmp_path: Path) -> None:
    rule = build_polkit_rule("ali", allow_hibernate=True, allow_hybrid_sleep=True, allow_suspend_then_hibernate=True)
    assert 'subject.active' in rule
    assert 'subject.local' in rule
    assert 'subject.user === "ali"' in rule
    assert "org.freedesktop.login1.hibernate" in rule

    with pytest.raises(ValueError):
        build_polkit_rule("ali; rm -rf /")

    updated = plan_grub_resume_update('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"', "UUID-123", resume_offset=999)
    assert "resume=UUID=UUID-123" in updated
    assert "resume_offset=999" in updated
    assert "quiet splash" in updated

    plan = build_swapfile_plan(8, "/swapfile")
    assert plan[0] == ["fallocate", "-l", "8G", "/swapfile"]

    grub_file = tmp_path / "grub"
    grub_file.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet"\n')
    bstore = PowerBackupStore(tmp_path / "backups")
    rec = bstore.create_backup([grub_file])
    assert rec.backup_id
    assert len(bstore.list_backups()) == 1


def test_power_page_ui_rendering_tr_and_en(tmp_path: Path) -> None:
    assert localize_dbus_capability("yes", "tr") == ("Hazır", "success")
    assert localize_dbus_capability("challenge", "en") == ("Auth Required", "warning")

    win = SimpleNamespace(preferences=SimpleNamespace(language="tr"))
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    ctrl = PowerPageController(win, container)
    container.show_all()

    report = PowerReadinessReport(
        capabilities=PowerCapabilities("yes", "challenge", "no"),
        memory_swap=read_memory_swap_info(tmp_path / "none1", tmp_path / "none2"),
        secure_boot=SecureBootInfo("disabled", ""),
        kernel_resume=read_kernel_resume_info(tmp_path / "none3", tmp_path / "none4", tmp_path / "none5"),
        nvidia=NvidiaPowerInfo(False, {}),
    )
    ext = ExtensionStatus(
        uuid=HIBERNATE_EXT_UUID,
        installed=True,
        enabled=True,
        state="enabled",
        installed_version="42",
        gnome_shell_version="46.0",
        compatible=True,
        install_path=str(tmp_path),
        is_system=False,
    )
    pk = PolkitRuleStatus(True, "/etc/polkit-1/rules.d/85-zorin-desktop-studio-hibernate.rules", True, True, True)
    ctrl._on_loaded(report, ext, pk)
    assert ctrl._has_loaded
    assert not ctrl.ext_install_btn.get_sensitive()
    assert ctrl.ext_disable_btn.get_sensitive()
    assert ctrl.polkit_remove_btn.get_sensitive()

    win.preferences.language = "en"
    ctrl.refresh_texts()
    assert ctrl.btn_hibernate.get_label() == "Hibernate"
