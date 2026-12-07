"""Passive USB, SDR and Bluetooth inventories. No radio or SDR device is opened."""

from pathlib import Path
import re

from .linux import ancestor_usb
from .usb_inventory import UsbInventory


def changes(previous, current):
    if previous is None or current is None:
        return []
    before = {item["port"]: item for item in previous}
    after = {item["port"]: item for item in current}
    result = []
    for port in sorted(before.keys() | after.keys()):
        lhs, rhs = before.get(port), after.get(port)
        if lhs is None:
            result.append({"kind": "usb_added", "port": port, "id": rhs["id"]})
        elif rhs is None:
            result.append({"kind": "usb_removed", "port": port, "id": lhs["id"]})
        elif any(lhs[key] != rhs[key] for key in ("id", "busnum", "devnum")):
            result.append({"kind": "usb_replaced", "port": port, "id": rhs["id"], "previous_id": lhs["id"]})
        elif lhs["status"] != rhs["status"]:
            result.append({"kind": "usb_status_changed", "port": port, "id": rhs["id"], "status": rhs["status"]})
    return result


def descriptor(device):
    return " ".join(device.get(key) or "" for key in ("manufacturer", "name")).lower()


def sdr_model(device):
    text = descriptor(device)
    if re.search(r"rtl.?sdr\s*blog.*\bv3\b", text):
        return "RTL-SDR Blog V3"
    if re.search(r"hamgeek.*(?:ad9363|pluto)|(?:ad9363|pluto).*hamgeek", text):
        return "HamGeek AD9363 / Pluto-compatible"
    if device["id"] in {"0456:b673", "0456:b674"} or re.search(r"plutosdr|adalm.pluto", text):
        return "Pluto-compatible"
    if re.search(r"\b(rtl[- ]sdr|airspy|hackrf|limesdr|sdrplay|usrp)\b", text):
        return device["name"] or "Recognised USB SDR"
    if device["id"] in {"0bda:2832", "0bda:2838"}:
        return "RTL2832U USB receiver (model unconfirmed)"
    return None


def nordic_dongle(device):
    return device["id"] == "1915:521f" or bool(re.search(r"\b(?:nrf52840|pca10059)\b", descriptor(device)))


def bluez_objects(result):
    if not isinstance(result, dict):
        return None
    data = result.get("data")
    return data[0] if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict) else None


def bt_prop(values, key):
    field = values.get(key, {})
    return field.get("data") if isinstance(field, dict) else None


def bluetooth(directory, usb, commands):
    try:
        nodes = [node for node in sorted(directory.iterdir()) if re.fullmatch(r"hci\d+", node.name)]
    except OSError:
        nodes = None
    nordic = None if usb is None else [{"port": device["port"], "id": device["id"], "name": device["name"],
                                       "mode": "bootloader" if device["id"] == "1915:521f" else None}
                                      for device in usb if nordic_dongle(device)]
    if not nodes:
        return {"adapters": None if nodes is None else [], "connections": None if nodes is None else [],
                "connected": None, "active": None, "nordic": nordic}, []
    objects = bluez_objects(commands.json("busctl", "--system", "--json=short", "--auto-start=no", "call",
                            "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"))
    adapters, connections = [], []
    usb_by_port = {item["port"]: item["id"] for item in usb or ()}
    complete = objects is not None
    for node in nodes:
        path = f"/org/bluez/{node.name}"
        props = (objects or {}).get(path, {}).get("org.bluez.Adapter1")
        powered = bt_prop(props, "Powered") if props is not None else None
        device_states = []
        for devpath, interfaces in (objects or {}).items():
            dev = interfaces.get("org.bluez.Device1")
            if dev is None or devpath.rpartition("/")[0] != path:
                continue
            connected = bt_prop(dev, "Connected")
            device_states.append(connected)
            if connected is True:
                connections.append({"adapter": node.name, "name": bt_prop(dev, "Alias") or bt_prop(dev, "Name")})
        known = props is not None and all(type(value) is bool for value in device_states)
        connected = True if any(value is True for value in device_states) else False if known else None
        complete &= known
        parent = ancestor_usb(node / "device")
        adapters.append({"name": node.name, "usb_id": usb_by_port.get(parent.name) if parent else None,
                         "alias": bt_prop(props, "Alias") if props is not None else None,
                         "powered": powered, "connected": connected, "active": None})
    return {"adapters": adapters, "connections": connections if complete or connections else None,
            "connected": True if connections else False if complete else None, "active": None, "nordic": nordic}, (
                [] if complete else ["bt.bluez"])


class PeripheralCollector:
    def __init__(self, sys=Path("/sys"), *, inventory=None):
        self.sys = sys
        self.inventory = inventory if inventory is not None else UsbInventory()
        self.previous_usb = None
        self.sdr_seen = False

    def sample(self, commands):
        devices = self.inventory.snapshot()
        events = changes(self.previous_usb, devices)
        if devices is not None:
            self.previous_usb = devices
        sdrs = [{"port": device["port"], "id": device["id"], "model": model, "status": device["status"]}
                for device in devices or () if (model := sdr_model(device)) is not None]
        self.sdr_seen |= bool(sdrs)
        present = True if sdrs else False if devices is not None and self.sdr_seen else None
        status = "unknown"
        if sdrs:
            status = "connected" if any(row["status"] == "connected" for row in sdrs) else "blocked"
        elif present is False:
            status = "disconnected"
        sdr = {"devices": sdrs if devices is not None else None, "present": present, "status": status,
               "stream": None, "rx": None, "tx": None}
        bt, errors = bluetooth(self.sys / "class/bluetooth", devices, commands)
        if devices is None:
            errors.append("usb.inventory")
        return {"usb": devices, "sdr": sdr, "bt": bt}, errors, events

    def close(self):
        self.inventory.close()
