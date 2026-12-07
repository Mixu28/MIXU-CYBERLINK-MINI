"""Read-only Linux primitives shared by the collectors and USB discovery."""

import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None


def integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def ancestor_usb(path):
    try:
        path = path.resolve(strict=True)
    except OSError:
        return None
    for candidate in (path, *path.parents):
        if (candidate / "idVendor").is_file() and (candidate / "idProduct").is_file():
            return candidate
    return None


def usb_id(path):
    if path is not None:
        vendor, product = read(path / "idVendor"), read(path / "idProduct")
        if vendor and product:
            return f"{vendor}:{product}".lower()
    return None


def speed_kbps(value):
    try:
        speed = round(float(value) * 1000)
    except (TypeError, ValueError, OverflowError):
        return None
    return speed if 0 < speed <= 0xFFFFFFFF else None


def udev_properties(path):
    """Read the udev database's regular tmpfs file, never a device attribute."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                return {}
            raw = file.read(32769)
    except OSError:
        return {}
    if len(raw) > 32768:
        return {}
    return dict(line[2:].split("=", 1) for line in raw.decode("utf-8", "replace").splitlines()
                if line.startswith("E:") and "=" in line)


def udev_text(properties, key):
    encoded = properties.get(f"ID_{key}_ENC")
    if encoded:
        return re.sub(rb"\\x([0-9a-fA-F]{2})", lambda match: bytes.fromhex(match[1].decode()),
                      encoded.encode()).decode("utf-8", "replace")
    return properties.get(f"ID_{key}_FROM_DATABASE") or properties.get(f"ID_{key}")


class CommandBudget:
    """Keep local metadata queries within a single sampling interval."""

    def __init__(self, seconds=0.65, missing=None):
        self.deadline = time.monotonic() + seconds
        self.missing = missing if missing is not None else set()

    def run(self, *args):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0 or args[0] in self.missing:
            return None
        try:
            env = {**os.environ, "LC_ALL": "C"}
            if args[0] == "iw":
                env["PATH"] = env.get("PATH", os.defpath) + os.pathsep + "/usr/sbin:/sbin"
            return subprocess.check_output(
                args, text=True, env=env,
                stderr=subprocess.DEVNULL, timeout=min(remaining, 0.22),
            ).strip()
        except FileNotFoundError:
            self.missing.add(args[0])
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
        return None

    def json(self, *args):
        text = self.run(*args)
        try:
            return json.loads(text) if text is not None else None
        except ValueError:
            return None
