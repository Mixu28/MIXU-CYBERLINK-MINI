from contextlib import nullcontext
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from mini_host import HostEngine
from mini_host.collector import Collector, project
from mini_host.engine import freshness
from mini_host.linux import CommandBudget, speed_kbps
from mini_host.peripherals import PeripheralCollector, bluetooth, changes, nordic_dongle, sdr_model
from mini_host.usb_inventory import UsbInventory, usb_inventory
from mini_host.protocol import frame
from mini_host.system import SystemCollector
from mini_host.transport import (DeviceIdentityChanged, Dongle, SenderAlreadyRunning,
                                 discover_candidates, open_port, sender_lock, tty_identity)
from mini_host.wlan import (WirelessCollector, classify, compare, default_routes, iw_interfaces,
                            preferred, rate, read_expectations, validate_expectations)


DEVICE = Dongle("/dev/ttyACM0", "/sys/devices/mini", "Test MINI", 12000, 1, 2, 1)


def fixture():
    return {
        "system": {"host": "parrot", "cpu_pct": 12, "ram_pct": 20, "cpu_temperature_c": 49.5,
                   "uptime_s": 200, "disk": {"used_pct": 30}},
        "wlan": {"adapters": [], "wire": {"adapter": "wlp2s0", "actual": {"mode": "managed", "channel": 11,
                     "metric": 600, "role": "idle", "frequency_mhz": 2462}, "desired": None,
                     "rx_bps": 0, "tx_bps": 12}},
        "sdr": {"present": None, "status": "unknown", "stream": None, "rx": None, "tx": None},
        "usb": [], "bt": {"adapters": [{"name": "hci0", "powered": True}],
                          "connected": False, "active": None}, "source_errors": [],
    }


def put(directory, attributes):
    directory.mkdir(parents=True, exist_ok=True)
    for name, value in attributes.items():
        (directory / name).write_text(str(value), encoding="utf-8")


class FixtureInventory:
    def __init__(self, path):
        self.path = path

    def snapshot(self):
        return usb_inventory(self.path)


class Commands:
    def __init__(self, replies=None):
        self.replies = replies or {}
        self.calls = []

    def run(self, *args):
        self.calls.append(args)
        return self.replies.get(args)

    def json(self, *args):
        return self.run(*args)


class CollectorFixture:
    def sample(self):
        return fixture(), [], []


class Port:
    def __init__(self, broken=False):
        self.lines = []
        self.closed = False
        self.broken = broken

    def write(self, data):
        self.lines.append(data)
        if self.broken:
            self.broken = False
            return 1
        return len(data)

    def close(self):
        self.closed = True


def wait_for(predicate, seconds=3):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class ProtocolTests(unittest.TestCase):
    def test_wire_schema_zero_null_and_host_only_fields(self):
        data = json.loads(frame(project(fixture(), DEVICE), "mini03_fixture", 0))
        self.assertEqual(set(data), {"v", "session", "seq", "system", "wlan", "sdr", "usb", "bt", "alerts"})
        self.assertEqual(set(data["system"]), {"cpu_pct", "ram_pct", "host"})
        self.assertEqual(data["wlan"]["rx_bps"], 0)
        self.assertIsNone(data["wlan"]["actual"]["role"])
        self.assertNotIn("frequency_mhz", data["wlan"]["actual"])
        self.assertIsNone(data["sdr"]["present"])
        self.assertIs(data["bt"]["connected"], False)
        self.assertIsNone(data["bt"]["active"])
        self.assertEqual(data["usb"]["speed_kbps"], 12000)
        self.assertIsNone(data["alerts"]["hardware_fault"])

    def test_line_length_session_and_sequence_boundaries(self):
        sample = project(fixture(), DEVICE)
        for session, seq in [(None, 0), ("bad!", 0), ("a" * 32, 0), ("ok", True), ("ok", 1 << 32)]:
            with self.assertRaises(ValueError):
                frame(sample, session, seq)
        sample["bt"]["adapters"] = ["hci0"] * 8
        packet = frame(sample, "good_1", (1 << 32) - 1)
        self.assertLessEqual(len(packet), 1025)
        self.assertTrue(packet.endswith(b"\n"))
        self.assertEqual(len(json.loads(packet)["bt"]["adapters"]), 4)

    def test_wire_strict_values(self):
        sample = project(fixture(), DEVICE)
        sample["system"].update(host="non-ascii-é", cpu_pct=True, ram_pct=200)
        sample["wlan"].update(actual={"mode": "access-point", "channel": 0, "metric": -1, "role": "unknown"})
        doc = json.loads(frame(sample, "valid", 0))
        self.assertEqual(doc["system"], dict.fromkeys(("host", "cpu_pct", "ram_pct")))
        self.assertEqual(doc["wlan"]["actual"], dict.fromkeys(("mode", "channel", "metric", "role")))


class WirelessTests(unittest.TestCase):
    def test_routes_priorities_and_unknown(self):
        ipv4 = default_routes([{"dev": "wlan_ext", "metric": 50}, {"dev": "wlp2s0", "metric": 600},
                               {"dev": "down0", "metric": 1, "flags": ["linkdown"]}])
        ipv6 = default_routes([{"dev": "wlp2s0", "metric": 1024}])
        self.assertEqual(preferred(ipv4)["interface"], "wlan_ext")
        self.assertEqual(classify(ipv4, "wlan_ext"), {"metric": 50, "role": "primary"})
        self.assertEqual(classify(ipv4, "wlp2s0"), {"metric": 600, "role": "backup"})
        self.assertEqual(classify(ipv6, "wlan_ext")["role"], "idle")
        self.assertEqual(classify(ipv6, "wlp2s0")["role"], "primary")
        self.assertEqual(classify(None, "wlp2s0")["role"], "unknown")
        self.assertEqual(classify([(None, 50)], "wlp2s0")["role"], "unknown")
        self.assertEqual(classify([("a", 50), ("b", 50)], "a")["role"], "unknown")
        self.assertEqual(classify(default_routes([{"dev": "a"}]), "a")["metric"], 0)

    def test_desired_comparison_and_field_validation(self):
        self.assertEqual(compare({"mode": "managed"}, {})[0], "unknown")
        self.assertEqual(compare({"mode": "managed"}, {"mode": "managed"})[0], "match")
        self.assertEqual(compare({"mode": None}, {"mode": "managed"})[0], "unknown")
        status, diff = compare({"mode": "monitor", "role_ipv6": "unknown"}, {"mode": "managed", "role_ipv6": "backup"})
        self.assertEqual(status, "mismatch")
        self.assertEqual(diff, [{"field": "mode", "expected": "managed", "observed": "monitor"}])
        self.assertEqual(read_expectations(None), {})
        for data in ({"x": {"channel": 234}}, {"x": {"metric_ipv4": True}}, {"x": {"command": "ignored"}},
                     {"x": {"role_ipv6": "unknown"}}):
            with self.assertRaises(ValueError):
                validate_expectations(data)

    def test_iw_read_only_parsing_and_rates(self):
        state = iw_interfaces("phy#0\n\tInterface wlan0\n\t\ttype managed\n\t\tchannel 11 (2462 MHz), width: 20 MHz\n"
                              "phy#1\n\tInterface mon0\n\t\ttype monitor\n\t\tchannel 36 (5180 MHz)\n")
        self.assertEqual(state, {"wlan0": ("managed", 11, 2462), "mon0": ("monitor", 36, 5180)})
        self.assertEqual(rate(500, 530, 2), 15)
        self.assertEqual(rate(500, 500, 2), 0)
        self.assertIsNone(rate(500, 3, 2))
        self.assertIsNone(rate(500, 530, 0))

    def test_wireless_inventory_distinguishes_usb_pci_and_both_families(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("wifi_int", "wifi_usb", "wifi_idle"):
                node = root / name
                put(node, {"ifindex": {"wifi_int": 3, "wifi_usb": 4, "wifi_idle": 5}[name],
                           "operstate": "down" if name == "wifi_idle" else "up"})
                put(node / "statistics", {"rx_bytes": 1000, "tx_bytes": 2000})
                put(node / "wireless", {})
                if name != "wifi_int":
                    put(node / "device", {"idVendor": "0e8d" if name == "wifi_usb" else "0bda", "idProduct": "7612" if name == "wifi_usb" else "8812"})
                else:
                    put(node / "device", {"vendor": "0x8086", "device": "0x1234"})
                    (node / "device" / "subsystem").symlink_to(root / "pci", target_is_directory=True)
            commands = Commands({
                ("ip", "-j", "-4", "route", "show", "table", "main", "default"):
                    [{"dev": "wifi_usb", "metric": 50}, {"dev": "wifi_int", "metric": 600}],
                ("ip", "-j", "-6", "route", "show", "table", "main", "default"): [{"dev": "wifi_int", "metric": 1024}],
                ("iw", "dev"): "phy#0\n\tInterface wifi_int\n\t\ttype managed\n\t\tchannel 11 (2462 MHz)\n"
                               "phy#1\n\tInterface wifi_usb\n\t\ttype managed\n\t\tchannel 36 (5180 MHz)\n"
                               "phy#2\n\tInterface wifi_idle\n\t\ttype managed\n",
            })
            collector = WirelessCollector(root, {"wifi_usb": {"mode": "managed", "metric_ipv4": 50}})
            usb = [{"path": str(root / "wifi_usb/device"), "id": "0e8d:7612", "name": "COMFAST", "removable": "removable"},
                   {"path": str(root / "wifi_idle/device"), "id": "0bda:8812", "name": "ALFA", "removable": "removable"}]
            before, errors = collector.sample(commands, usb)
            self.assertEqual(errors, [])
            self.assertEqual(before["preferred"]["ipv4"]["interface"], "wifi_usb")
            self.assertEqual(before["preferred"]["ipv6"]["interface"], "wifi_int")
            idle, internal, external = before["adapters"]
            self.assertEqual((idle["mode"], idle["channel"], idle["frequency_mhz"]), ("managed", None, None))
            self.assertEqual(idle["routing"]["ipv4"], {"metric": None, "role": "idle"})
            self.assertEqual(internal["routing"]["ipv4"], {"metric": 600, "role": "backup"})
            self.assertEqual(external["routing"]["ipv4"], {"metric": 50, "role": "primary"})
            self.assertEqual(internal["attachment"], "internal")
            self.assertEqual(external["attachment"], "external")
            self.assertEqual(external["usb_id"], "0e8d:7612")
            self.assertEqual(external["comparison"], "match")
            self.assertEqual(before["wire"]["adapter"], "wifi_usb")
            self.assertIsNone(before["wire"]["rx_bps"])
            put(root / "wifi_usb/statistics", {"rx_bytes": 1010, "tx_bytes": 2000})
            later, _ = collector.sample(commands, usb)
            self.assertGreater(later["wire"]["rx_bps"], 0)
            self.assertEqual(later["wire"]["tx_bps"], 0)


class SourceTests(unittest.TestCase):
    def test_system_data_from_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            put(proc, {"stat": "cpu 10 0 0 90 0 0 0 0", "meminfo": "MemTotal: 1000 kB\nMemAvailable: 600 kB", "uptime": "123.8 1"})
            put(proc / "class/hwmon/hwmon0", {"name": "coretemp", "temp1_input": 51000, "temp1_label": "Package id 0"})
            system = SystemCollector(proc, proc, proc)
            put(proc, {"stat": "cpu 40 0 0 160 0 0 0 0"})
            data, errors = system.sample()
            self.assertEqual(errors, [])
            self.assertEqual((data["cpu_pct"], data["ram_pct"], data["uptime_s"], data["cpu_temperature_c"]), (30, 40, 123, 51.0))
            self.assertGreater(data["disk"]["total_bytes"], 0)

    def test_individual_source_failure_is_isolated(self):
        collector = Collector()
        with patch.object(collector.system, "sample", side_effect=ValueError("broken")), \
             patch.object(collector.wlan, "sample", return_value=(fixture()["wlan"], [])), \
             patch.object(collector.peripherals, "sample", return_value=({"usb": [], "bt": {}, "sdr": {}}, [], [])):
            sample, errors, _ = collector.sample()
        self.assertEqual(errors, ["system.collector"])
        self.assertIsNone(sample["system"]["cpu_pct"])
        self.assertEqual(sample["wlan"]["wire"]["adapter"], "wlp2s0")

    def test_usb_sdr_and_nordic_identities_do_not_claim_radio_activity(self):
        self.assertEqual(sdr_model({"name": "RTL-SDR Blog V3", "id": "0bda:2838"}), "RTL-SDR Blog V3")
        self.assertIn("unconfirmed", sdr_model({"name": "DVB-T", "id": "0bda:2838"}))
        self.assertEqual(sdr_model({"name": "PlutoSDR", "id": "0456:b673"}), "Pluto-compatible")
        self.assertIn("HamGeek", sdr_model({"manufacturer": "HamGeek", "name": "AD9363", "id": "0456:b673"}))
        self.assertTrue(nordic_dongle({"name": "DFU", "id": "1915:521f"}))
        self.assertEqual(speed_kbps("480"), 480000)
        self.assertEqual(speed_kbps("1.5"), 1500)
        self.assertIsNone(speed_kbps("unknown"))

    def test_usb_hub_driver_connection_and_inventory_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysroot = Path(tmp)
            usb = sysroot / "bus/usb/devices"
            place = sysroot / "physical/1-1"
            put(place, {"bDeviceClass": "09"})
            device = place / "1-1.1"
            put(device, {"idVendor": "303a", "idProduct": "1001", "serial": "SYNTHETIC-MINI-A",
                         "speed": 12, "busnum": 1, "devnum": 2, "authorized": 1, "dev": "189:1"})
            udev = sysroot / "udev"
            put(udev, {"c189:1": "E:ID_SERIAL_SHORT=SYNTHETIC-MINI-A\nE:ID_VENDOR=Espressif\n"})
            usb.mkdir(parents=True)
            (usb / "1-1.1").symlink_to(device, target_is_directory=True)
            interface = usb / "1-1.1:1.0"
            interface.mkdir()
            (interface / "driver").symlink_to(sysroot / "cdc_acm", target_is_directory=True)
            before = usb_inventory(usb, udev_dir=udev)
            self.assertNotIn("serial", before[0])
            self.assertEqual((before[0]["hub"], before[0]["drivers"], before[0]["speed_kbps"]), ("1-1", ["cdc_acm"], 12000))
            put(device, {"devnum": 3})
            after = usb_inventory(usb, udev_dir=udev)
            self.assertEqual(changes(before, after)[0]["kind"], "usb_replaced")
            self.assertEqual(changes(after, [])[0]["kind"], "usb_removed")
            self.assertEqual(changes([], after)[0]["kind"], "usb_added")

    def test_optional_sdr_disconnect_after_known_presence(self):
        with tempfile.TemporaryDirectory() as tmp:
            sysroot = Path(tmp)
            put(sysroot / "class/bluetooth", {})
            usb = sysroot / "bus/usb/devices"
            usb.mkdir(parents=True)
            collector = PeripheralCollector(sysroot, inventory=FixtureInventory(usb))
            self.assertIsNone(collector.sample(Commands())[0]["sdr"]["present"])
            device = usb / "1-2"
            put(device, {"idVendor": "0bda", "idProduct": "2838", "product": "RTL2838UHIDIR"})
            current, errors, _ = collector.sample(Commands())
            self.assertEqual(errors, [])
            self.assertEqual(current["sdr"]["status"], "connected")
            self.assertIn("RTL2832U", current["sdr"]["devices"][0]["model"])
            self.assertIsNone(current["sdr"]["stream"])
            self.assertIsNone(current["sdr"]["rx"])
            sample = fixture()
            sample["sdr"] = current["sdr"]
            sdr_wire = json.loads(frame(project(sample, DEVICE), "mini07_fixture", 0))["sdr"]
            self.assertEqual(sdr_wire, {"present": True, "rx": None, "tx": None, "stream": None})
            put(device, {"authorized": 0})
            blocked, _, _ = collector.sample(Commands())
            self.assertIs(blocked["sdr"]["present"], True)
            self.assertEqual(blocked["sdr"]["status"], "blocked")
            (device / "idProduct").unlink()
            removed, errors, events = collector.sample(Commands())
            self.assertEqual(errors, [])
            self.assertEqual(removed["sdr"]["status"], "disconnected")
            self.assertEqual(events[0]["kind"], "usb_removed")

    def test_bluez_only_queries_existing_objects_and_unknown_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hci0").mkdir()
            args = ("busctl", "--system", "--json=short", "--auto-start=no", "call",
                    "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
            commands = Commands({args: {"data": [{
                "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": {"data": True}}},
                "/org/bluez/hci0/dev_A": {"org.bluez.Device1": {"Connected": {"data": True}, "Alias": {"data": "Fixture"}}},
            }]}})
            bt, errors = bluetooth(root, [], commands)
            self.assertEqual(errors, [])
            self.assertEqual(commands.calls, [args])
            self.assertIs(bt["adapters"][0]["powered"], True)
            self.assertIs(bt["connected"], True)
            self.assertIsNone(bt["active"])
            self.assertEqual(bt["connections"], [{"adapter": "hci0", "name": "Fixture"}])
            unknown, errors = bluetooth(root, [], Commands())
            self.assertIsNone(unknown["connected"])
            self.assertEqual(errors, ["bt.bluez"])

    def test_command_timeout_is_reported_as_unavailable(self):
        with patch("mini_host.linux.subprocess.check_output", side_effect=FileNotFoundError) as call:
            budget = CommandBudget()
            self.assertIsNone(budget.run("missing-test-program"))
            self.assertIsNone(budget.run("missing-test-program"))
            self.assertEqual(call.call_count, 1)

    def test_iw_can_be_found_outside_the_desktop_path(self):
        with patch.dict(os.environ, {"PATH": "/usr/bin"}), patch("mini_host.linux.subprocess.check_output", return_value="") as call:
            CommandBudget().run("iw", "dev")
        self.assertIn("/usr/sbin", call.call_args.kwargs["env"]["PATH"].split(os.pathsep))

    def test_hub_manufacturer_is_not_read_and_static_metadata_is_cached(self):
        from mini_host import usb_inventory as module
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usb, udev = root / "usb", root / "udev"
            put(usb / "1-1", {"idVendor": "05e3", "idProduct": "0610", "dev": "189:3", "busnum": 1, "devnum": 4})
            put(udev, {"c189:3": "E:ID_VENDOR_ENC=Genesys\\x20Logic\n"})
            original = module.read
            def no_manufacturer(path):
                if path.name == "manufacturer":
                    raise AssertionError("Known blocking attribute must not be accessed")
                return original(path)
            with patch.object(module, "read", no_manufacturer):
                cache = {}
                first = usb_inventory(usb, cache=cache, udev_dir=udev)
                put(udev, {"c189:3": ""})
                warm = usb_inventory(usb, cache=cache, udev_dir=udev)
                put(usb / "1-1", {"devnum": 5})
                replugged = usb_inventory(usb, cache=cache, udev_dir=udev)
            self.assertEqual(first[0]["manufacturer"], "Genesys Logic")
            self.assertEqual(warm, first)
            self.assertIsNone(replugged[0]["manufacturer"])
            self.assertEqual(len(cache), 1)

    @unittest.skipUnless(sys.platform == "linux", "Isolated worker uses Linux descriptors")
    def test_blocked_usb_helper_does_not_stop_sender_or_accumulate_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.mkfifo(root / "blocked-attribute")
            args = (sys.executable, "-B", "-c", "import sys; open(sys.argv[1]).read()", str(root / "blocked-attribute"))
            inventory = UsbInventory(lock_path=root / "worker.lock", worker_args=args)
            second = UsbInventory(lock_path=root / "worker.lock", worker_args=args)
            port = Port()
            collector = Collector()
            collector.peripherals.inventory = inventory
            engine = HostEngine(interval=.1, collector_factory=lambda: collector, discover_devices=lambda: (DEVICE,),
                                serial_factory=lambda _device: port, lock_factory=lambda: sender_lock(root))
            try:
                self.assertTrue(engine.approve_device(DEVICE))
                engine.start()
                self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 3))
                child = inventory.child
                self.assertIsNotNone(child)
                self.assertIsNone(second.snapshot())
                self.assertIsNone(second.child)
                self.assertIn("usb.inventory", engine.snapshot()["sample"]["source_errors"])
                with patch("mini_host.usb_inventory.STALE", .1):
                    self.assertTrue(wait_for(lambda: child.poll() is not None))
                self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 6))
                self.assertTrue(engine.stop(timeout=1))
                self.assertTrue(port.closed)
                self.assertIsNone(inventory.child)
            finally:
                engine.stop()
                inventory.close()
                second.close()


class TransportTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux", "Uses Linux character-device metadata fixtures")
    def test_candidate_metadata_and_ambiguous_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tty, dev, udev = root / "tty", root / "dev", root / "udev"
            aliases = dev / "serial/by-id"
            aliases.mkdir(parents=True)
            args = tty, dev, udev
            self.assertEqual(discover_candidates(*args), ())

            def add(number, serial, builtin):
                name = f"ttyACM{number}"
                put(tty / name / "device", {"idVendor": "303a", "idProduct": "1001"})
                char = dev / name
                char.symlink_to(builtin)
                rdev = char.stat().st_rdev
                db = udev / f"c{os.major(rdev)}:{os.minor(rdev)}"
                put(udev, {db.name: f"E:ID_VENDOR_ID=303a\nE:ID_MODEL_ID=1001\nE:ID_SERIAL_SHORT={serial}\n"})
                alias = aliases / f"usb-fixture_{serial}-if00"
                alias.symlink_to(char)
                return alias, db

            alias, db = add(7, "SYNTHETIC-MINI-A", "/dev/null")
            candidate, = discover_candidates(*args)
            self.assertEqual(candidate.tty, str(dev / "ttyACM7"))
            self.assertEqual(candidate.tty_identity, tty_identity((dev / "ttyACM7").stat()))
            self.assertNotIn("SYNTHETIC-MINI-A", repr(candidate))
            self.assertIsNone(candidate.speed_kbps)
            other_alias, other_db = add(8, "SYNTHETIC-MINI-B", "/dev/zero")
            self.assertEqual(len(discover_candidates(*args)), 2)
            other_db.write_text(db.read_text(), encoding="utf-8")
            self.assertEqual(discover_candidates(*args), ())
            other_db.write_text("E:ID_VENDOR_ID=9999\nE:ID_MODEL_ID=1001\n", encoding="utf-8")
            self.assertEqual(discover_candidates(*args), (candidate,))
            alias.unlink()
            self.assertEqual(discover_candidates(*args), ())
            alias.symlink_to(dev / "ttyACM8")
            self.assertEqual(discover_candidates(*args), ())
            alias.unlink()
            alias.symlink_to(dev / "ttyACM7")
            replacement, = discover_candidates(*args)
            self.assertNotEqual(candidate, replacement)
            self.assertTrue(other_alias.is_symlink())

    def test_port_revalidates_before_and_after_open(self):
        port = Mock()
        port.fileno.return_value = 31
        with patch("serial.Serial", return_value=port) as factory, patch("mini_host.transport.discover_candidates", return_value=()):
            with self.assertRaises(DeviceIdentityChanged):
                open_port(DEVICE)
            port.open.assert_not_called()
            self.assertTrue(factory.call_args.kwargs["exclusive"])
        identity = Path(__file__).stat()
        approved = Dongle(DEVICE.tty, DEVICE.usb_path, DEVICE.product, None, None, None,
                          identity.st_rdev, tty_identity(identity))
        with patch("serial.Serial", return_value=port), patch("mini_host.transport.os.fstat", return_value=identity):
            with patch("mini_host.transport.discover_candidates", side_effect=[(approved,), ()]):
                with self.assertRaises(DeviceIdentityChanged):
                    open_port(approved)
            port.open.assert_called_once()
            port.write.assert_not_called()
            self.assertTrue(port.close.called)
            with patch("mini_host.transport.discover_candidates", return_value=(approved,)):
                self.assertIs(open_port(approved), port)

    @unittest.skipUnless(sys.platform == "linux", "Linux flock")
    def test_lock_excludes_parallel_writers_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            with sender_lock(tmp):
                with self.assertRaises(SenderAlreadyRunning):
                    with sender_lock(tmp):
                        self.fail("Lock admitted a second sender")
            with sender_lock(tmp):
                self.assertTrue((Path(tmp) / "sender.lock").is_file())


class EngineTests(unittest.TestCase):
    def make_engine(self, discover_devices=lambda: (DEVICE,), serial_factory=lambda _device: Port(),
                    approve=True, **options):
        options.setdefault("lock_factory", nullcontext)
        options.setdefault("history_size", 3)
        options.setdefault("collector_factory", CollectorFixture)
        engine = HostEngine(interval=0.1, discover_devices=discover_devices, serial_factory=serial_factory, **options)
        self.addCleanup(engine.stop)
        if approve:
            self.assertTrue(engine.approve_device(DEVICE))
        return engine

    def test_start_stop_bounded_history_and_snapshot_ownership(self):
        port = Port()
        engine = self.make_engine(serial_factory=lambda _: port)
        self.assertTrue(engine.start())
        self.assertFalse(engine.start())
        self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 5))
        state = engine.snapshot()
        self.assertEqual(state["initialization"]["completed"], 5)
        self.assertIsNone(state["transport"]["dongle_processing_confirmed"])
        self.assertEqual(len(engine.history()), 3)
        state["sample"]["system"]["cpu_pct"] = 99
        self.assertEqual(engine.snapshot()["sample"]["system"]["cpu_pct"], 12)
        self.assertTrue(engine.stop())
        self.assertTrue(port.closed)
        self.assertEqual(engine.snapshot()["engine_state"], "stopped")

    def test_reconnect_keeps_session_and_revalidates_device(self):
        candidate = [DEVICE]
        ports = []

        def open_test(_device):
            port = Port()
            ports.append(port)
            return port

        engine = self.make_engine(lambda: tuple(filter(None, candidate)), open_test)
        engine.start()
        self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 1))
        first = json.loads(ports[0].lines[0])
        candidate[0] = None
        self.assertTrue(wait_for(lambda: engine.snapshot()["usb_state"] == "lost"))
        self.assertTrue(ports[0].closed)
        self.assertIn("dongle_lost", [item["code"] for item in engine.snapshot()["alerts"]])
        candidate[0] = Dongle("/dev/ttyACM7", DEVICE.usb_path, DEVICE.product, 12000, 1, 4, 7)
        self.assertTrue(wait_for(lambda: len(engine.history()) == 3))
        self.assertEqual(len(ports), 1)
        self.assertEqual(engine.snapshot()["device_approval"], "device_reapproval")
        self.assertFalse(engine.approve_device(DEVICE))
        self.assertTrue(engine.approve_device(candidate[0]))
        self.assertTrue(wait_for(lambda: len(ports) == 2 and ports[1].lines))
        again = json.loads(ports[1].lines[0])
        self.assertEqual(first["session"], again["session"])
        self.assertGreater(again["seq"], first["seq"])

    def test_partial_write_alert_reports_and_resumes_at_new_line(self):
        first, next_port = Port(broken=True), Port()
        choices = iter((first, next_port))
        engine = self.make_engine(serial_factory=lambda _: next(choices))
        engine.start()
        self.assertTrue(wait_for(lambda: engine.snapshot()["usb_state"] == "error"))
        self.assertTrue(first.closed)
        self.assertIn("telemetry_send", [item["code"] for item in engine.snapshot()["alerts"]])
        self.assertEqual(engine.snapshot()["device_approval"], "device_reapproval")
        self.assertTrue(engine.approve_device(DEVICE))
        self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 1))
        self.assertEqual(next_port.lines[0], b"\n")
        self.assertEqual(json.loads(next_port.lines[1])["seq"], 1)

    def test_unconfirmed_candidates_never_open_and_active_swap_revokes_approval(self):
        candidates = [DEVICE, Dongle("/dev/ttyACM7", "/sys/devices/second", "Synthetic", None, None, None, 2)]
        opened = Mock(side_effect=lambda _: Port())
        engine = self.make_engine(lambda: tuple(candidates), opened, approve=False)
        engine.start()
        self.assertTrue(wait_for(lambda: len(engine.history()) >= 2))
        opened.assert_not_called()
        self.assertEqual(engine.snapshot()["device_approval"], "device_unapproved")
        selected = candidates[1]
        self.assertTrue(engine.approve_device(selected))
        self.assertTrue(wait_for(lambda: engine.snapshot()["transport"]["frames_written"] > 0))
        opened.assert_called_once_with(selected)
        self.assertNotIn("tty_identity", engine.snapshot()["dongle"])
        self.assertNotIn("serial", engine.snapshot()["dongle"])
        candidates.remove(selected)
        self.assertTrue(wait_for(lambda: engine.snapshot()["device_approval"] == "device_reapproval"))
        self.assertEqual(opened.call_count, 1)
        self.assertTrue(engine.approve_device(DEVICE))
        self.assertTrue(wait_for(lambda: opened.call_count == 2))
        self.assertTrue(engine.stop())
        self.assertEqual(engine.snapshot()["device_approval"], "device_unapproved")

    def test_identity_change_at_open_keeps_port_closed_until_reapproved(self):
        opened = Mock(side_effect=DeviceIdentityChanged("synthetic hotplug"))
        engine = self.make_engine(serial_factory=opened)
        engine.start()
        self.assertTrue(wait_for(lambda: engine.snapshot()["device_approval"] == "device_reapproval"))
        opened.assert_called_once_with(DEVICE)
        self.assertEqual(engine.snapshot()["transport"]["frames_written"], 0)

    def test_failure_acquiring_writer_lock_is_visible(self):
        def blocked():
            raise SenderAlreadyRunning("fixture lock")
        engine = self.make_engine(lock_factory=blocked)
        engine.start()
        self.assertTrue(wait_for(lambda: engine.snapshot()["engine_state"] == "error"))
        self.assertIn("sender_busy", [item["code"] for item in engine.snapshot()["alerts"]])

    def test_freshness_thresholds(self):
        self.assertEqual(freshness(None), "UNKNOWN")
        self.assertEqual(freshness(1.999), "CURRENT")
        self.assertEqual(freshness(2), "STALE")
        self.assertEqual(freshness(5), "OFFLINE")


if __name__ == "__main__":
    unittest.main()
