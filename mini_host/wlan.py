"""Read wireless state, routing priorities and counter deltas without changing them."""

import json
from pathlib import Path
import re
import time

from .linux import ancestor_usb, integer, read
from .protocol import UINT32_MAX

ROLE = ("primary", "backup", "idle", "unknown")


def read_expectations(path):
    if path is None:
        return {}
    with Path(path).open(encoding="utf-8") as file:
        return validate_expectations(json.load(file))


def validate_expectations(data):
    if not isinstance(data, dict):
        raise ValueError("Expected WLAN settings must be an object keyed by interface")
    for name, wanted in data.items():
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,15}", name) or not isinstance(wanted, dict) or not wanted:
            raise ValueError(f"Invalid expected WLAN interface: {name}")
        for key, value in wanted.items():
            if key == "mode":
                valid = value in ("managed", "monitor")
            elif key in ("channel", "frequency_mhz", "metric_ipv4", "metric_ipv6"):
                low, high = {"channel": (1, 233), "frequency_mhz": (1, 120000)}.get(key, (0, UINT32_MAX))
                valid = type(value) is int and low <= value <= high
            elif key in ("role_ipv4", "role_ipv6"):
                valid = value in ROLE[:3]
            else:
                valid = False
            if not valid:
                raise ValueError(f"Invalid expected WLAN value: {name}.{key}")
    return data


def default_routes(raw):
    if not isinstance(raw, list):
        return None
    routes = []
    for route in raw:
        if not isinstance(route, dict):
            return None
        if route.get("type", "unicast") != "unicast" or "linkdown" in (route.get("flags") or ()):
            continue
        metric = route.get("metric", 0)
        if type(metric) is not int or not 0 <= metric <= UINT32_MAX:
            return None
        if isinstance(route.get("nexthops"), list):
            if not all(isinstance(hop, dict) for hop in route["nexthops"]):
                return None
            hops = [hop for hop in route["nexthops"] if "linkdown" not in (hop.get("flags") or ())]
            devices = [hop.get("dev") for hop in hops]
        else:
            devices = [route.get("dev")]
        if not all(device is None or isinstance(device, str) for device in devices):
            return None
        routes.extend((device, metric) for device in devices)
    return routes


def preferred(routes):
    if not routes:
        return {"interface": None, "interfaces": [], "metric": None}
    metric = min(value for _, value in routes)
    choices = {name for name, value in routes if value == metric}
    names = sorted(name for name in choices if name is not None)
    return {"interface": names[0] if len(choices) == len(names) == 1 else None,
            "interfaces": names, "metric": metric}


def classify(routes, name):
    if routes is None:
        return {"metric": None, "role": "unknown"}
    own = [value for device, value in routes if device == name]
    best = preferred(routes)
    if not own:
        # A nexthop object with opaque device identity prevents an IDLE assertion.
        return {"metric": None, "role": "unknown" if any(dev is None for dev, _ in routes) else "idle"}
    metric = min(own)
    role = "backup" if metric > best["metric"] else "primary" if best["interface"] == name else "unknown"
    return {"metric": metric, "role": role}


def rate(previous, current, seconds):
    if previous is None or current is None or previous < 0 or current < previous or seconds <= 0:
        return None
    return round((current - previous) / seconds)


def iw_interfaces(output):
    if output is None:
        return None
    entries = {}
    for match in re.finditer(r"(?m)^[ \t]*Interface (\S+)\s*$", output):
        body = re.split(r"(?m)^[ \t]*(?:Interface\s|phy#)", output[match.end():], maxsplit=1)[0]
        mode = re.search(r"(?m)^[ \t]*type (managed|monitor)\s*$", body)
        radio = re.search(r"(?m)^[ \t]*channel (\d+) \((\d+) MHz\)", body)
        entries[match.group(1)] = (
            mode.group(1) if mode else None,
            int(radio.group(1)) if radio else None,
            int(radio.group(2)) if radio else None,
        )
    return entries


def radio_state(node, iw_state, commands):
    mode, channel, frequency = iw_state or (None, None, None)
    if read(node / "type") == "803":
        mode = "monitor"
    if mode is None:
        profile = commands.run("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", node.name)
        if profile and re.fullmatch(r"[0-9a-fA-F-]{36}", profile):
            configured = commands.run("nmcli", "-g", "802-11-wireless.mode", "connection", "show", "uuid", profile)
            if configured == "infrastructure":
                mode = "managed"
    if channel is None and mode != "monitor":
        output = commands.run("nmcli", "-t", "--escape", "no", "-f", "IN-USE,CHAN,FREQ",
                              "device", "wifi", "list", "--rescan", "no", "ifname", node.name)
        match = re.search(r"(?m)^\*:(\d+):(\d+) MHz$", output or "")
        if match:
            channel, frequency = map(int, match.groups())
    return mode, channel, frequency


def adapter_hardware(device, commands, usb_devices):
    try:
        resolved = device.resolve(strict=True)
    except OSError:
        return {"attachment": "unknown", "bus": None, "model": None, "driver": None, "usb_id": None}
    driver = (resolved / "driver").resolve().name if (resolved / "driver").is_symlink() else None
    usb_parent = ancestor_usb(resolved)
    if usb_parent is not None:
        usb = usb_devices.get(str(usb_parent), {})
        removable = (usb.get("removable") or "").lower()
        attachment = "internal" if removable == "fixed" else "external" if removable == "removable" else "usb"
        return {"attachment": attachment, "bus": "usb", "model": usb.get("name"),
                "driver": driver, "usb_id": usb.get("id")}
    bus = (resolved / "subsystem").resolve().name
    attachment = "internal" if bus in {"pci", "platform", "sdio"} else "unknown"
    model = None
    if not model:
        props = commands.run("udevadm", "info", "--query=property", "--path", str(resolved))
        properties = dict(line.split("=", 1) for line in (props or "").splitlines() if "=" in line)
        model = properties.get("ID_MODEL_FROM_DATABASE") or properties.get("ID_MODEL")
        if not model:
            vendor, product = read(resolved / "vendor"), read(resolved / "device")
            model = f"{vendor}:{product}" if vendor and product else None
    return {"attachment": attachment, "bus": bus, "model": model, "driver": driver, "usb_id": None}


def compare(values, wanted):
    if not wanted:
        return "unknown", []
    missing, differences = False, []
    for key, goal in wanted.items():
        observed = values.get(key)
        if observed is None or observed == "unknown":
            missing = True
        elif observed != goal:
            differences.append({"field": key, "expected": goal, "observed": observed})
    return ("mismatch" if differences else "unknown" if missing else "match"), differences


def projected_route(adapter, family):
    return {"mode": adapter["mode"], "channel": adapter["channel"], **adapter["routing"][family]}


def projection(adapter, family):
    wanted = adapter["expected"]
    return {"adapter": adapter["name"], "actual": projected_route(adapter, family),
            "desired": {"mode": wanted.get("mode"), "channel": wanted.get("channel"),
                        "metric": wanted.get(f"metric_{family}"), "role": wanted.get(f"role_{family}")}
            if wanted else None, "rx_bps": adapter["rx_bps"], "tx_bps": adapter["tx_bps"]}


class WirelessCollector:
    def __init__(self, directory=Path("/sys/class/net"), expected=None):
        self.directory = directory
        self.expected = expected or {}
        self.previous = {}
        self.hardware = {}
        self.radios = {}
        self.usb_topology = None

    def sample(self, commands, usb_devices=None):
        errors = []
        routes = {family: default_routes(commands.json("ip", "-j", flag, "route", "show", "table", "main", "default"))
                  for family, flag in (("ipv4", "-4"), ("ipv6", "-6"))}
        errors.extend(f"wlan.routes.{family}" for family, entries in routes.items() if entries is None)
        iw = iw_interfaces(commands.run("iw", "dev"))
        try:
            nodes = sorted(self.directory.iterdir())
        except OSError:
            nodes = []
            errors.append("wlan.inventory")
        now = time.monotonic()
        usb_by_path = {item["path"]: item for item in (usb_devices or ())}
        topology = {(key, row["id"], row.get("devnum"), row.get("name")) for key, row in usb_by_path.items()}
        usb_changed = topology != self.usb_topology
        self.usb_topology = topology
        adapters, fresh, hardware, radios = [], {}, {}, {}
        for node in nodes:
            if node.name not in (iw or {}) and not ((node / "wireless").is_dir() or (node / "phy80211").exists()):
                continue
            key = (node.name, read(node / "ifindex"))
            cache = self.hardware.get(key)
            if cache is None or now - cache[0] >= 30 or usb_changed and cache[1]["bus"] == "usb":
                cache = (now, adapter_hardware(node / "device", commands, usb_by_path))
            hardware[key] = cache
            radio = self.radios.get(key)
            if radio is None or now - radio[0] >= 3 or (iw and node.name in iw):
                radio = (now, radio_state(node, (iw or {}).get(node.name), commands))
            radios[key] = radio
            mode, channel, frequency = radio[1]
            status = read(node / "operstate")
            if mode is None and status in {"up", "unknown"}:
                errors.append(f"wlan.radio.{node.name}")
            counters = tuple(integer(read(node / "statistics" / field)) for field in ("rx_bytes", "tx_bytes"))
            prior = self.previous.get(key)
            rx, tx = (rate(a, b, now - prior[0]) for a, b in zip(prior[1], counters)) if prior and key[1] else (None, None)
            if all(value is None for value in counters):
                errors.append(f"wlan.counters.{node.name}")
            routing = {family: classify(entries, node.name) for family, entries in routes.items()}
            wanted = self.expected.get(node.name, {})
            measured = {"mode": mode, "channel": channel, "frequency_mhz": frequency}
            measured.update({f"{key}_{family}": value for family, result in routing.items() for key, value in result.items()})
            state, differences = compare(measured, wanted)
            adapters.append({"name": node.name, **cache[1], "operstate": status, "mode": mode, "channel": channel,
                             "frequency_mhz": frequency, "rx_bps": rx, "tx_bps": tx, "routing": routing,
                             "expected": wanted, "comparison": state, "differences": differences})
            fresh[key] = now, counters
        for name in self.expected.keys() - {adapter["name"] for adapter in adapters}:
            if "wlan.inventory" not in errors:
                errors.append(f"wlan.expected_missing.{name}")
        self.previous, self.hardware, self.radios = fresh, hardware, radios
        choices = [(adapter["routing"][family]["metric"], index, adapter["name"], family, adapter)
                   for index, family in enumerate(("ipv4", "ipv6")) for adapter in adapters
                   if adapter["routing"][family]["metric"] is not None]
        # IPv4 is the firmware default. Use IPv6 when no Wi-Fi IPv4 route is known.
        if choices:
            _, _, _, family, selected = min(choices, key=lambda candidate: (candidate[1], candidate[0], candidate[2]))
        else:
            selected = min(adapters, key=lambda item: (item["operstate"] != "up", item["name"]), default=None)
            family = "ipv4"
        return {"adapters": adapters, "preferred": {family: preferred(entries) if entries is not None else None
                                                     for family, entries in routes.items()},
                "firmware_adapter": selected["name"] if selected else None, "firmware_family": family,
                "wire": projection(selected, family) if selected else None}, errors
