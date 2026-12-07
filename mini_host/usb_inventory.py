"""Isolated USB discovery with a bounded, nonblocking cache for telemetry."""

import errno
import fcntl
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from .linux import integer, read, speed_kbps, udev_properties, udev_text, usb_id
from .transport import lock_directory

MAX_RECORDS = 128
MAX_PACKET = 128 * 1024
PERIOD = 1.0
STALE = 3.5
BACKOFF = 8.0


def usb_inventory(directory, *, cache=None, udev_dir=Path("/run/udev/data")):
    """Run only in the USB worker. USB identity and static metadata have separate lifetimes."""
    cache = {} if cache is None else cache
    try:
        nodes = sorted(directory.iterdir())
    except OSError:
        return None
    drivers, devices, live = {}, [], set()
    for node in nodes:
        if ":" in node.name and (node / "driver").is_symlink():
            device = node.name.split(":", 1)[0]
            drivers.setdefault(device, set()).add((node / "driver").resolve().name)
    for node in nodes:
        device_id = usb_id(node)
        if device_id is None:
            continue
        try:
            resolved = node.resolve(strict=True)
        except OSError:
            continue
        busnum, devnum = integer(read(node / "busnum")), integer(read(node / "devnum"))
        key = (node.name, device_id, busnum, devnum, resolved.stat().st_ino)
        live.add(key)
        if key not in cache:
            dev = read(node / "dev")
            properties = udev_properties(udev_dir / ("c" + dev)) if dev else {}
            port = node.name
            hub = port.rsplit(".", 1)[0] if "." in port else "usb" + port.split("-")[0] if "-" in port else None
            cache[key] = {
                "path": str(resolved), "port": port, "id": device_id,
                "manufacturer": udev_text(properties, "VENDOR"),
                "name": udev_text(properties, "MODEL") or read(node / "product"),
                "hub": hub, "removable": read(node / "removable"),
                "speed_kbps": speed_kbps(read(node / "speed")), "busnum": busnum, "devnum": devnum,
            }
        device_drivers = drivers.get(node.name, set())
        if not device_drivers and (node / "driver").is_symlink():
            device_drivers = {(node / "driver").resolve().name}
        devices.append({**cache[key], "drivers": sorted(device_drivers),
                        "status": "blocked" if read(node / "authorized") == "0" else "connected"})
        if len(devices) >= MAX_RECORDS:
            break
    for key in cache.keys() - live:
        del cache[key]
    return devices


class UsbInventory:
    """One owned helper. A dead, kernel-stuck worker retains its per-user lock."""

    def __init__(self, *, lock_path=None, worker_args=None):
        self.lock_path = lock_path
        self.worker_args = worker_args or (sys.executable, "-B", "-m", "mini_host.usb_inventory")
        self.child = self.channel = None
        self.latest = None
        self.last = self.retry = 0.0

    def _start(self, now):
        self.retry = now + BACKOFF
        path = self.lock_path or lock_directory() / "usb-inventory.lock"
        lock = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                return
            parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            try:
                self.child = subprocess.Popen((*self.worker_args, str(child.fileno())),
                                              pass_fds=(child.fileno(), lock), stdin=subprocess.DEVNULL,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                parent.close()
                raise
            finally:
                child.close()
            parent.setblocking(False)
            self.channel, self.last = parent, now
        finally:
            # The inherited descriptor prevents duplicates even across app restarts.
            os.close(lock)

    def _terminate(self):
        if self.channel is not None:
            self.channel.close()
            self.channel = None
        if self.child is not None and self.child.poll() is None:
            self.child.kill()
        self.latest = None

    def snapshot(self):
        now = time.monotonic()
        if self.child is not None and self.child.poll() is not None:
            self.close()
            self.retry = now + BACKOFF
        if self.child is None and now >= self.retry:
            try:
                self._start(now)
            except OSError:
                return None
        if self.channel is not None:
            # Bound work even if several packets were queued while telemetry was busy.
            for _ in range(8):
                try:
                    packet = self.channel.recv(MAX_PACKET + 1)
                    if not packet or len(packet) > MAX_PACKET:
                        self._terminate()
                        break
                    value = json.loads(packet)
                    if value is not None and not isinstance(value, list):
                        raise ValueError("Invalid USB worker response")
                    self.latest, self.last = value, now
                except BlockingIOError:
                    break
                except (OSError, ValueError):
                    self._terminate()
                    break
            if self.channel is not None and now - self.last >= STALE:
                self._terminate()
                self.retry = now + BACKOFF
        return self.latest

    def close(self):
        self._terminate()
        if self.child is not None:
            try:
                self.child.wait(timeout=.15)
            except subprocess.TimeoutExpired:
                # A noninterruptible kernel syscall can still hold the lock in the helper.
                pass
            self.child = None


def serve(fd):
    cache = {}
    with socket.socket(fileno=fd) as channel:
        channel.setblocking(False)
        while True:
            try:
                rows = usb_inventory(Path("/sys/bus/usb/devices"), cache=cache)
            except (OSError, RuntimeError):
                rows = None
            packet = json.dumps(rows, separators=(",", ":")).encode()
            try:
                channel.send(packet if len(packet) <= MAX_PACKET else b"null")
            except BlockingIOError:
                pass
            except OSError:
                return
            time.sleep(PERIOD)


if __name__ == "__main__":
    serve(int(sys.argv[1]))
