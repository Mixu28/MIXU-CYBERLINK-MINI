"""One local sample for the host API and a restricted MINI02 projection."""

import logging
import socket

from .linux import CommandBudget
from .peripherals import PeripheralCollector
from .system import SystemCollector
from .wlan import WirelessCollector

LOG = logging.getLogger(__name__)


def read_source(name, call, fallback):
    try:
        return call()
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        LOG.debug("Data source failed: %s", name, exc_info=True)
        return fallback


class Collector:
    def __init__(self, expected=None):
        self.system = SystemCollector()
        self.wlan = WirelessCollector(expected=expected)
        self.peripherals = PeripheralCollector()
        self.missing_commands = set()

    def sample(self):
        commands = CommandBudget(missing=self.missing_commands)
        system, system_errors = read_source("system", self.system.sample, (
            {"host": socket.gethostname(), "cpu_pct": None, "ram_pct": None, "cpu_temperature_c": None},
            ["system.collector"],
        ))
        peripherals, peripheral_errors, events = read_source("peripherals", lambda: self.peripherals.sample(commands), (
            {"usb": None, "sdr": {"present": None, "status": "unknown"},
             "bt": {"adapters": None, "connected": None, "active": None}},
            ["peripherals.collector"], [],
        ))
        wlan, wlan_errors = read_source("wlan", lambda: self.wlan.sample(commands, peripherals["usb"]), (
            {"adapters": [], "preferred": {"ipv4": None, "ipv6": None}, "firmware_adapter": None,
             "firmware_family": None, "wire": None}, ["wlan.collector"],
        ))
        return ({"system": system, "wlan": wlan, **peripherals},
                system_errors + wlan_errors + peripheral_errors, events)

    def close(self):
        self.peripherals.close()


def project(sample, device):
    bt = sample["bt"]
    adapters = bt["adapters"]
    usb = {"name": device.product, "speed_kbps": device.speed_kbps, "online": True}
    return {"system": sample["system"], "wlan": sample["wlan"]["wire"], "sdr": sample["sdr"], "usb": usb,
            "bt": {"adapters": [item["name"] for item in adapters] if adapters is not None else None,
                   "connected": bt["connected"], "active": bt["active"]},
            "alerts": {"hardware_fault": True if any(code.startswith("wlan.expected_missing.") for code in sample["source_errors"]) else None}}
