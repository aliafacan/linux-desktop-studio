"""UDisks SMART access with a fixed allowlist and system Polkit authorization."""

from dataclasses import dataclass

from gi.repository import Gio, GLib

from .permissions import device_number
from .smartctl import parse_smartctl

_BUS = "org.freedesktop.UDisks2"
_BLOCK = _BUS + ".Block"
_DRIVE = _BUS + ".Drive"
_ATA = _DRIVE + ".Ata"
_NVME = _BUS + ".NVMe.Controller"
_TESTS = {"short", "extended", "conveyance", "abort"}
_NVME_FLAGS = ("spare", "temperature", "degraded", "readonly", "volatile_mem", "pmr_readonly")


@dataclass(frozen=True)
class TestResult:
    ok: bool
    code: str = ""


class UDisksDrive:
    def __init__(self, bus, path, interface, properties, drive):
        self.bus, self.path, self.interface = bus, path, interface
        self.properties, self.drive = properties, drive

    @classmethod
    def find(cls, device):
        number = device_number(device.path)
        if number is None:
            return None
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            objects, = bus.call_sync(
                _BUS, "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager",
                "GetManagedObjects", None, None, Gio.DBusCallFlags.NONE, 2500, None,
            ).unpack()
        except GLib.Error:
            return None
        for interfaces in objects.values():
            block = interfaces.get(_BLOCK, {})
            if block.get("DeviceNumber") != number:
                continue
            path = block.get("Drive")
            if path not in objects:
                continue
            drive = objects[path].get(_DRIVE, {})
            if device.serial and drive.get("Serial", "").strip() != device.serial:
                continue
            for interface in (_NVME, _ATA):
                if interface in objects[path]:
                    return cls(bus, path, interface, objects[path][interface], drive)
        return None

    def _call(self, method, variant, *, interactive=False):
        flags = Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION if interactive else Gio.DBusCallFlags.NONE
        return self.bus.call_sync(_BUS, self.path, self.interface, method, variant,
                                  None, flags, 90_000 if interactive else 3000, None).unpack()

    @property
    def test_status(self):
        status = self.properties.get("SmartSelftestStatus")
        if status in ("inprogress", "in-progress"):
            return "running"
        if status == "success":
            return None  # UDisks also reports success when no test has run.
        if isinstance(status, str) and (status.startswith("aborted") or status in {"ctrl_reset", "ns_removed"}):
            return "aborted"
        if isinstance(status, str) and (status.startswith("error") or status.startswith("failed") or status.startswith("fatal") or status.endswith("_fail")):
            return "failed"
        return None

    def measure(self):
        measured = self.properties.get("SmartUpdated")
        if not measured:
            return None
        properties = self.properties
        temperature = properties.get("SmartTemperature")
        celsius = round(temperature - 273.15) if temperature and temperature > 0 else None
        if self.interface == _NVME:
            options = {"auth.no_user_interaction": GLib.Variant("b", True)}
            try:
                values, = self._call("SmartGetAttributes", GLib.Variant("(a{sv})", (options,)))
            except GLib.Error:
                values = {}
            flags = properties.get("SmartCriticalWarning", [])
            bits = sum(1 << index for index, flag in enumerate(_NVME_FLAGS) if flag in flags)
            if any(flag not in _NVME_FLAGS for flag in flags):
                bits |= 64
            sensors = [round(value - 273.15) if value else None for value in values.get("temp_sensors", [])]
            raw = {"nvme_smart_health_information_log": {
                **values, "critical_warning": bits, "temperature": celsius,
                "temperature_sensors": sensors, "power_on_hours": properties.get("SmartPowerOnHours"),
            }}
            parsed = parse_smartctl(raw)
            parsed["data_read_bytes"] = values.get("total_data_read")
            parsed["data_written_bytes"] = values.get("total_data_written")
        else:
            if not properties.get("SmartEnabled"):
                return None
            seconds = properties.get("SmartPowerOnSeconds")
            options = {"auth.no_user_interaction": GLib.Variant("b", True), "nowakeup": GLib.Variant("b", True)}
            try:
                values, = self._call("SmartGetAttributes", GLib.Variant("(a{sv})", (options,)))
            except GLib.Error:
                values = []
            table = [{
                "id": entry[0], "name": entry[1], "value": entry[3], "worst": entry[4], "thresh": entry[5],
                "raw": {"value": entry[6] if entry[7] in (1, 3) else None},
            } for entry in values]
            parsed = parse_smartctl({
                "smart_status": {"passed": not properties["SmartFailing"]},
                "temperature": {"current": celsius},
                "power_on_time": {"hours": seconds // 3600 if seconds else None},
                "ata_smart_attributes": {"table": table},
            })
            if properties.get("SmartNumAttributesFailing", 0) > 0:
                parsed["warnings"].append("smart_threshold")
            if properties.get("SmartNumBadSectors", 0) > 0 and "pending_sectors" not in parsed["warnings"]:
                parsed["warnings"].append("bad_sectors")
        if self.test_status == "failed":
            parsed["warnings"].append("self_test_failed")
        if parsed["warnings"] and parsed["status"] == "healthy":
            parsed["status"] = "attention"
        parsed["self_test_status"] = self.test_status
        remaining = properties.get("SmartSelftestPercentRemaining", -1)
        if self.test_status == "running" and 0 <= remaining <= 100:
            parsed["self_test_progress"] = 100 - remaining
            parsed["self_test_options"] = {"abort": None}
        parsed["measured_timestamp"] = measured
        return parsed

    def refresh(self):
        options = {"nowakeup": GLib.Variant("b", True)} if self.interface == _ATA else {}
        try:
            self._call("SmartUpdate", GLib.Variant("(a{sv})", (options,)), interactive=True)
        except GLib.Error as exc:
            remote = Gio.DBusError.get_remote_error(exc) or ""
            if "WouldWakeup" in remote:
                return TestResult(False, "sleeping")
            return TestResult(False, "permission_denied" if "NotAuthorized" in remote else "unsupported")
        return TestResult(True)

    def perform_test(self, action):
        if action not in _TESTS or (action == "conveyance" and self.interface != _ATA):
            return TestResult(False, "unsupported")
        if (action == "abort") != (self.test_status == "running"):
            return TestResult(False, "busy")
        try:
            if action == "abort":
                self._call("SmartSelftestAbort", GLib.Variant("(a{sv})", ({},)), interactive=True)
            else:
                self._call("SmartSelftestStart", GLib.Variant("(sa{sv})", (action, {})), interactive=True)
        except GLib.Error as exc:
            remote = Gio.DBusError.get_remote_error(exc) or ""
            return TestResult(False, "permission_denied" if "NotAuthorized" in remote else "unsupported")
        return TestResult(True)
