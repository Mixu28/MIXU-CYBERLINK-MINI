"""Encode only fields understood by the frozen MINI02 v1 firmware."""

import json
import re

UINT32_MAX = (1 << 32) - 1
MAX_PAYLOAD = 1024
SESSION = re.compile(r"[A-Za-z0-9_-]{1,31}")


def uint(value, maximum=UINT32_MAX, minimum=0):
    return value if type(value) is int and minimum <= value <= maximum else None


def flag(value):
    return value if type(value) is bool else None


def label(value):
    return value if isinstance(value, str) and re.fullmatch(r"[ -~]{1,31}", value) else None


def enum(value, allowed):
    return value if value in allowed else None


def route(data):
    if data is None:
        return None
    return {
        "mode": enum(data.get("mode"), ("managed", "monitor")),
        "channel": uint(data.get("channel"), 233, 1),
        "metric": uint(data.get("metric")),
        "role": enum(data.get("role"), ("primary", "backup")),
    }


def frame(sample, session, seq):
    if not isinstance(session, str) or not SESSION.fullmatch(session) or uint(seq) is None:
        raise ValueError("Invalid MINI02 session or sequence")
    system, wlan, sdr, usb, bt, alerts = (sample[key] for key in ("system", "wlan", "sdr", "usb", "bt", "alerts"))
    if wlan is not None:
        wlan = {
            "adapter": label(wlan.get("adapter")), "actual": route(wlan.get("actual")),
            "desired": route(wlan.get("desired")), "rx_bps": uint(wlan.get("rx_bps")),
            "tx_bps": uint(wlan.get("tx_bps")),
        }
    adapters = bt.get("adapters")
    if adapters is not None:
        adapters = [label(name) for name in adapters]
        adapters = adapters[:4] if all(adapters) else None
    data = {
        "v": 1, "session": session, "seq": seq,
        "system": {"host": label(system.get("host")), "cpu_pct": uint(system.get("cpu_pct"), 100),
                   "ram_pct": uint(system.get("ram_pct"), 100)},
        "wlan": wlan,
        "sdr": {"present": flag(sdr.get("present")), "rx": flag(sdr.get("rx")), "tx": flag(sdr.get("tx")),
                "stream": enum(sdr.get("stream"), ("idle", "running", "error"))},
        "usb": {"name": label(usb.get("name")), "online": flag(usb.get("online")),
                "speed_kbps": uint(usb.get("speed_kbps"), minimum=1)},
        "bt": {"adapters": adapters, "connected": flag(bt.get("connected")), "active": flag(bt.get("active"))},
        "alerts": {"hardware_fault": flag(alerts.get("hardware_fault"))},
    }
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("MINI02 frame exceeds 1024 bytes")
    return payload + b"\n"
