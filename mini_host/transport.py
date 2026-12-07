"""Find USB candidates without opening ports and verify a selected attachment."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import errno
import os
from pathlib import Path
import re
import stat

from .linux import ancestor_usb, udev_properties, udev_text

VID_PID = "303a:1001"


class SenderAlreadyRunning(RuntimeError):
    pass


class DeviceIdentityChanged(OSError):
    pass


@dataclass(frozen=True)
class Dongle:
    tty: str
    usb_path: str
    product: str | None
    speed_kbps: int | None
    busnum: int | None
    devnum: int | None
    tty_rdev: int
    tty_identity: tuple[int, int, int] | None = None
    attachment: tuple | None = None
    manufacturer: str | None = None


def tty_identity(info):
    return info.st_dev, info.st_ino, info.st_rdev


def discover_candidates(tty_dir=Path("/sys/class/tty"), dev_dir=Path("/dev"), udev_dir=Path("/run/udev/data")):
    """Return possible devices with corroborating udev, by-id and sysfs metadata."""
    matches = []
    identities = Counter()
    aliases = tuple((dev_dir / "serial/by-id").glob("usb-*"))
    for node in sorted(tty_dir.glob("ttyACM*")):
        if not re.fullmatch(r"ttyACM[0-9]+", node.name):
            continue
        path = dev_dir / node.name
        try:
            info = path.stat()
            if not stat.S_ISCHR(info.st_mode):
                continue
            database = udev_dir / f"c{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
            record = database.stat()
            props = udev_properties(database)
            identity = props.get("ID_VENDOR_ID", "") + ":" + props.get("ID_MODEL_ID", "")
            serial = props.get("ID_SERIAL_SHORT", "")
            if identity.lower() != VID_PID or not re.fullmatch(r"[A-Za-z0-9_.:+-]{1,128}", serial):
                continue
            identities[serial.casefold()] += 1
            interface = props.get("ID_USB_INTERFACE_NUM")
            if interface is not None and not re.fullmatch(r"[0-9a-fA-F]{2}", interface):
                continue
            suffix = interface if interface is not None else r"[0-9a-f]{2}"
            pattern = rf"usb-.+_{re.escape(serial)}-if{suffix}"
            links = [alias for alias in aliases if re.fullmatch(pattern, alias.name, re.IGNORECASE)]
            if len(links) != 1 or not links[0].is_symlink() or links[0].resolve(strict=True) != path.resolve(strict=True):
                continue
            device = ancestor_usb(node / "device")
            if device is None:
                continue
            usb = device.stat()
            link = links[0].lstat()
            current = database.stat()
            if ((current.st_ino, current.st_ctime_ns) != (record.st_ino, record.st_ctime_ns)
                    or tty_identity(path.stat()) != tty_identity(info)):
                continue
            attachment = (usb.st_dev, usb.st_ino, record.st_ino, record.st_ctime_ns,
                          link.st_ino, link.st_ctime_ns)
            matches.append((serial.casefold(), Dongle(str(path), str(device), udev_text(props, "MODEL"),
                            None, None, None, info.st_rdev, tty_identity(info), attachment,
                            udev_text(props, "VENDOR"))))
        except (OSError, RuntimeError):
            continue
    return tuple(device for serial, device in matches if identities[serial] == 1)


def open_port(device):
    import serial

    port = serial.Serial(baudrate=115200, timeout=0, write_timeout=0.35, exclusive=True)
    port.port, port.dtr, port.rts = device.tty, False, False
    try:
        if device not in discover_candidates():
            raise DeviceIdentityChanged("USB identity changed before opening the serial port")
        port.open()
        info = os.fstat(port.fileno())
        valid = tty_identity(info) == device.tty_identity and device in discover_candidates()
        if not valid:
            raise DeviceIdentityChanged("USB identity changed while opening the serial port")
        return port
    except BaseException:
        port.close()
        raise


def lock_directory():
    # One lock path per account, including from a desktop or SSH.
    directory = Path.home() / ".local/state/mixu-cyberlink-mini"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise PermissionError(f"Unsafe sender lock directory: {directory}")
    return directory


@contextmanager
def sender_lock(directory=None):
    import fcntl

    directory = lock_directory() if directory is None else Path(directory)
    fd = os.open(directory / "sender.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise PermissionError("Invalid MINI sender lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN):
                raise
            raise SenderAlreadyRunning("A MINI host engine already owns the sender lock") from exc
        yield
    finally:
        # Keep the inode in place so competing processes always contend on one lock.
        os.close(fd)
