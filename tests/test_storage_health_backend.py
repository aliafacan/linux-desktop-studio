import json
from pathlib import Path

from studio.storage_health.discovery import parse_lsblk
from studio.storage_health.exporter import export
from studio.storage_health.history import HealthHistory
from studio.storage_health.models import HealthSnapshot, HealthStatus
from studio.storage_health.nvme import data_units_to_bytes, parse_nvme
from studio.storage_health.smartctl import parse_smartctl

def test_lsblk_filters_virtual_devices_and_collects_partitions():
    payload={"blockdevices":[
        {"name":"loop0","type":"loop","size":1},
        {"name":"nvme0n1","path":"/dev/nvme0n1","type":"disk","size":1000,"model":"Fast","serial":"S1","tran":"nvme","children":[{"name":"nvme0n1p1","path":"/dev/nvme0n1p1","type":"part","mountpoint":"/","fstype":"ext4"}]},
    ]}
    disks=parse_lsblk(payload)
    assert len(disks)==1 and disks[0].kind=="nvme"
    assert disks[0].partitions==("/dev/nvme0n1p1",) and disks[0].mountpoints==("/",)

def test_identity_does_not_depend_on_device_path():
    a=parse_lsblk({"blockdevices":[{"name":"sda","path":"/dev/sda","type":"disk","serial":"same"}]})[0]
    b=parse_lsblk({"blockdevices":[{"name":"sdb","path":"/dev/sdb","type":"disk","serial":"same"}]})[0]
    assert a.identity==b.identity

def test_nvme_unit_is_512000_bytes():
    assert data_units_to_bytes(2)==1_024_000
    d=parse_nvme({"smart_status":{"passed":True},"nvme_smart_health_information_log":{"data_units_read":3,"data_units_written":4}})
    assert d["data_read_bytes"]==1_536_000 and d["data_written_bytes"]==2_048_000
    direct=parse_nvme({"critical_warning":0,"data_units_read":1,"data_units_written":2})
    assert direct["data_read_bytes"]==512000

def test_smartctl_nonzero_exit_bitmask_is_not_automatically_failure():
    d=parse_smartctl({"smart_status":{"passed":True}}, returncode=64)
    assert d["status"]=="healthy" and d["exit_bits"]==64
    assert parse_smartctl({}, returncode=8)["status"] == "critical"

def test_nvme_critical_warning_and_pending_sector_are_machine_readable():
    critical=parse_smartctl({"nvme_smart_health_information_log":{"critical_warning":1}})
    assert critical["status"]=="critical" and "nvme_critical_warning" in critical["warnings"]
    hdd=parse_smartctl({"smart_status":{"passed":True},"ata_smart_attributes":{"table":[{"name":"Current_Pending_Sector","raw":{"value":2}}]}})
    assert hdd["status"]=="attention" and hdd["pending_sectors"]==2

def test_invalid_smart_json_is_safe():
    assert parse_smartctl("not json")["code"]=="invalid_json"

def test_history_append_delete_and_bound(tmp_path: Path):
    store=HealthHistory(tmp_path/"history.json")
    for i in range(3): store.append(HealthSnapshot("disk",str(i),HealthStatus.HEALTHY),limit=2)
    assert len(store.load())==2
    assert "raw" not in store.load()[0]
    store.delete("disk")
    assert store.load()==[]

def test_export_masks_serial_by_default(tmp_path: Path):
    device=parse_lsblk({"blockdevices":[{"name":"sda","type":"disk","serial":"SECRET"}]})[0]
    snap=HealthSnapshot(device.identity,"now",HealthStatus.HEALTHY)
    assert "SECRET" not in export(device,snap,"json")
    assert "SECRET" in export(device,snap,"json",include_serial=True)


def test_nvme_cli_preserves_counters_and_converts_kelvin():
    result = parse_nvme(json.dumps({
        "critical_warning": 35, "temperature": 319, "temperature_sensor_1": 320,
        "avail_spare": 2, "spare_thresh": 5, "percent_used": 116,
        "data_units_written": "9007199254740993", "host_write_commands": 670,
    }))
    assert result["status"] == "critical"
    assert {"nvme_temperature", "nvme_spare", "nvme_persistent_region"} <= set(result["warnings"])
    assert result["temperature_c"] == 46
    assert result["temperature_sensor_1"] == 47
    assert result["percentage_used"] == 116
    assert result["host_write_commands"] == 670
    assert result["data_written_bytes"] == 9_007_199_254_740_993 * 512_000


def test_missing_access_and_standby_are_distinct():
    from studio.core.commands import CommandResult
    from studio.storage_health.smartctl import read

    def result(stdout="", stderr="", returncode=2, **flags):
        return lambda argv, **_: CommandResult(tuple(argv), returncode, stdout, stderr, **flags)

    assert read("/dev/sda", result(missing_binary=True))["code"] == "missing_tool"
    assert read("/dev/sda", result(stderr="Permission denied"))["status"] == "permission_required"
    assert read("/dev/sda", result(timed_out=True))["code"] == "timeout"
    sleeping = result(stdout='{"smartctl":{"messages":[{"string":"Device is in STANDBY mode"}]}}', returncode=3)
    assert read("/dev/sda", sleeping, no_wakeup=True)["code"] == "sleeping"


def test_inventory_tracks_encrypted_system_volume_and_rejects_nonphysical_paths():
    disk, = parse_lsblk({"blockdevices": [
        {"name": "vda", "path": "/dev/vda", "type": "disk"},
        {"name": "sdb", "path": "/dev/../tmp/file", "type": "disk"},
        {"name": "sda", "type": "disk", "rota": True, "children": [{
            "name": "sda1", "path": "/dev/sda1", "type": "part", "children": [{
                "path": "/dev/mapper/system", "type": "crypt", "fstype": "ext4",
                "mountpoints": ["/", None], "fsused": 5, "fsavail": 10,
            }],
        }]},
    ]})
    assert disk.kind == "hdd" and disk.system_disk
    assert not disk.persistent_identity
    assert disk.volumes[-1].used_bytes == 5 and disk.volumes[-1].free_bytes == 10


def test_cached_samples_and_unavailable_reads_do_not_duplicate_history(tmp_path):
    path = tmp_path / "history.json"
    store = HealthHistory(path)
    store.append(HealthSnapshot("disk", "0", HealthStatus.PERMISSION_REQUIRED))
    assert not path.exists()
    sample = HealthSnapshot("disk", "1", HealthStatus.HEALTHY, raw={"secret": True}, self_test_log=[{"private": "field"}])
    store.append(sample)
    store.append(sample)
    assert len(store.load("disk")) == 1
    assert "self_test_log" not in store.load()[0]
    assert path.stat().st_mode & 0o777 == 0o600


def test_all_report_formats_redact_raw_and_include_requested_history():
    disk, = parse_lsblk({"blockdevices": [{
        "name": "sda", "type": "disk", "serial": "PRIVATE-SERIAL",
        "mountpoints": ["/home/user/private"],
    }]})
    sample = HealthSnapshot(disk.identity, "now", HealthStatus.HEALTHY, raw={
        "serial_number": "PRIVATE-SERIAL", "wwn": "PRIVATE-WWN",
        "description": "PRIVATE-SERIAL /dev/sda /home/user/private",
    })
    for fmt in ("json", "txt", "csv", "md"):
        report = export(disk, sample, fmt, history=[{"measured_at": "past"}], include_raw=True)
        assert all(secret not in report for secret in ("PRIVATE-SERIAL", "PRIVATE-WWN", "/dev/sda", "/home/user/private"))
        assert "past" in report


def test_self_test_revalidates_identity_and_supported_action(monkeypatch):
    from studio.storage_health import service
    from studio.storage_health.models import PhysicalDevice
    from studio.storage_health.self_tests import TestResult

    disk = PhysicalDevice("disk", "/dev/sda", "sda")
    backend = service.StorageHealthService()
    target = type("Target", (), {"path": "/target", "perform_test": lambda self, action: TestResult(True)})()
    monkeypatch.setattr(backend, "devices", lambda: [])
    assert backend.self_test(disk, "anything").code == "unsupported"
    assert backend.self_test(disk, "short").code == "device_disconnected"
    monkeypatch.setattr(backend, "devices", lambda: [disk])
    monkeypatch.setattr(service.UDisksDrive, "find", lambda _: target)
    monkeypatch.setattr(backend, "_inspect", lambda *_: HealthSnapshot(
        disk.identity, "now", HealthStatus.HEALTHY, self_test_options={"short": 2},
    ))
    assert not backend.self_test(disk, "conveyance").ok
    assert backend.self_test(disk, "short").ok
    assert backend.self_test(disk, "short").code == "busy"


def test_realistic_smartctl_fixtures():
    folder = Path(__file__).parent / "fixtures" / "storage_health"
    nvme = json.loads((folder / "smartctl-nvme.json").read_text())
    assert parse_smartctl(nvme)["data_written_bytes"] == 13_024_000_000_000
    assert parse_smartctl(nvme)["status"] == "healthy"
    nvme["nvme_smart_health_information_log"].update(percentage_used=103, available_spare=5, media_errors=1)
    result = parse_smartctl(nvme)
    assert result["status"] == "attention"
    assert {"endurance_used", "nvme_spare", "media_errors"} <= set(result["warnings"])
    ata = json.loads((folder / "smartctl-ata.json").read_text())
    result = parse_smartctl(ata)
    assert result["status"] == "healthy" and result["crc_errors"] == 1
    assert result["data_written_bytes"] is None
    assert result["self_test_status"] == "success" and result["self_test_options"]["extended"] == 156
    ata["ata_smart_attributes"]["table"][0]["raw"]["value"] = 7
    ata["ata_smart_attributes"]["table"][1]["raw"]["value"] = 2
    result = parse_smartctl(ata)
    assert result["status"] == "attention" and result["reallocated_sectors"] == 7 and result["pending_sectors"] == 2
