"""Per-user file ownership and durable install/update transactions."""

import fcntl
import os
from pathlib import Path
import re
import subprocess
import tempfile
from contextlib import contextmanager

from package import ENTRY, MANIFEST, PRODUCT, WIDGET, Failure, bounded, checked_name, decode, digest, encoded, is_hash, version


def xdg(variable, fallback):
    setting = Path(os.environ.get(variable, ""))
    return (setting if setting.is_absolute() else Path.home() / fallback).resolve()


def present(path):
    return path.exists() or path.is_symlink()


def safe(path):
    if path.resolve() != path or any(char in str(path) for char in "\n\r"):
        raise Failure("unsafe", path)
    if present(path) and path.stat().st_uid != os.getuid():
        raise Failure("unsafe", path)
    return path


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write(path, data, mode=0o644, *, replace=False):
    safe(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix=".mini06-", dir=path.parent)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
        sync(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def unlink(path):
    path.unlink(missing_ok=True)
    sync(path.parent)


class Paths:
    def __init__(self):
        basename = "mixu-cyberlink-mini"
        data = xdg("XDG_DATA_HOME", ".local/share")
        configuration = xdg("XDG_CONFIG_HOME", ".config")
        self.root = data / basename
        self.config = configuration / basename
        self.logs = xdg("XDG_STATE_HOME", ".local/state") / basename / "logs"
        self.user_data = data / (basename + "-user")
        self.runtime = xdg("XDG_RUNTIME_DIR", ".local/state")
        self.lock = self.runtime / ".org.mixu.cyberlinkmini.deploy.lock"
        self.receipt = self.root / "installation.json"
        self.journal = self.root / "transaction.json"
        self.trust = self.config / "update-ed25519.pem"
        self.widget = data / "plasma/plasmoids" / WIDGET
        try:
            desktop = Path(subprocess.check_output(["xdg-user-dir", "DESKTOP"], text=True, timeout=3).strip())
            self.desktop = desktop.resolve() if desktop.is_absolute() and desktop.resolve() != Path.home().resolve() else None
        except (OSError, subprocess.SubprocessError):
            self.desktop = None
        self.links = {
            "menu": data / "applications" / (ENTRY + ".desktop"),
            "autostart": configuration / "autostart" / (ENTRY + ".desktop"),
            "launcher": self.root / "launch.py",
            "icon": self.root / "icon.png",
            "install": self.root / "control/install.sh",
            "uninstall": self.root / "control/uninstall.sh",
            "manager": self.root / "control/deployment/manager.py",
            "package": self.root / "control/deployment/package.py",
            "registry": self.root / "control/deployment/registry.py",
            "messages": self.root / "control/deployment/messages.json",
            "widget_metadata": self.widget / "metadata.json",
            "widget_qml": self.widget / "contents/ui/main.qml",
            "widget_icon": self.widget / "contents/images/cyberlink.png",
        }
        if self.desktop is not None:
            self.links["desktop"] = self.desktop / (ENTRY + ".desktop")

    @contextmanager
    def mutate(self):
        self.runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(safe(self.lock), os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Failure("busy") from exc
            yield
        finally:
            os.close(fd)

    def active_application(self):
        # The dev and packaged app share their normal Qt application lock.
        current = self.runtime / (PRODUCT + ".lock")
        if not current.is_file() or current.is_symlink():
            return False
        try:
            with current.open(encoding="utf-8") as file:
                pid = int(file.readline(32).strip())
            return pid > 1 and Path(f"/proc/{pid}").stat().st_uid == os.getuid()
        except (OSError, ValueError):
            return False


def slot_version(slot):
    if not isinstance(slot, str) or not re.fullmatch(r"[0-9.]+-[a-f0-9]{16}", slot):
        raise Failure("manifest")
    return version(slot.rsplit("-", 1)[0])


class Registry:
    def __init__(self, paths):
        self.paths = paths

    def files(self, receipt):
        if receipt is None:
            return {}
        if (not isinstance(receipt, dict) or set(receipt) != {"product", "active", "previous", "slots", "links"}
                or receipt["product"] != PRODUCT or not isinstance(receipt["slots"], dict)
                or not isinstance(receipt["links"], dict)):
            raise Failure("manifest")
        slots, previous = receipt["slots"], receipt["previous"]
        if (not 1 <= len(slots) <= 64 or not isinstance(receipt["active"], str) or receipt["active"] not in slots
                or (previous is not None and (not isinstance(previous, str) or previous not in slots or previous == receipt["active"]))):
            raise Failure("manifest")
        result = {}
        for slot, sources in slots.items():
            slot_version(slot)
            if not isinstance(sources, dict) or MANIFEST not in sources or len(sources) > 181:
                raise Failure("manifest")
            for name, checksum in sources.items():
                if not is_hash(checksum):
                    raise Failure("manifest")
                path = self.paths.root / "releases" / slot / checked_name(name)
                result[path] = checksum
        for key, info in receipt["links"].items():
            path = self.paths.links.get(key)
            if (path is None or not isinstance(info, dict) or set(info) != {"path", "sha256"}
                    or str(path) != info["path"] or not is_hash(info["sha256"])):
                raise Failure("unsafe", key)
            result[path] = info["sha256"]
        return result

    def current(self):
        path = safe(self.paths.receipt)
        if not present(path):
            return None
        receipt = decode(bounded(path, 2 * 1024 * 1024))
        self.files(receipt)
        return receipt

    def verify(self, receipt):
        for path, checksum in self.files(receipt).items():
            if not safe(path).is_file() or digest(bounded(path)) != checksum:
                raise Failure("changed", path)

    def cleanup(self, owned):
        parents = set()
        for path, checksum in owned.items():
            safe(path)
            if present(path):
                if not path.is_file() or digest(bounded(path)) != checksum:
                    raise Failure("changed", path)
                unlink(path)
            for root in (self.paths.root, self.paths.widget):
                if path.is_relative_to(root):
                    parents.update(parent for parent in path.parents if parent.is_relative_to(root) and parent != self.paths.root)
        for directory in sorted(parents, key=lambda p: len(p.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass  # Keep foreign files and their containing directories.

    def recover(self):
        path = safe(self.paths.journal)
        if not present(path):
            return False
        record = decode(bounded(path, 4 * 1024 * 1024))
        if not isinstance(record, dict) or set(record) != {"before", "after"}:
            raise Failure("manifest")
        before, after = record["before"], record["after"]
        old, new = self.files(before), self.files(after)
        current = self.current()
        if current == after:
            self.cleanup({p: sha for p, sha in old.items() if p not in new})
        elif current == before:
            self.cleanup({p: sha for p, sha in new.items() if p not in old})
        else:
            raise Failure("manifest")
        unlink(path)
        return True

    def commit(self, before, after, additions):
        old, new = self.files(before), self.files(after)
        self.verify(before)
        self.check_destinations(old, new)
        if set(additions) != new.keys() - old.keys():
            raise Failure("manifest")
        if before == after:
            return
        write(self.paths.journal, encoded({"before":before, "after":after}), 0o600)
        try:
            for path, (data, mode) in additions.items():
                if digest(data) != new[path]:
                    raise Failure("checksum", path)
                write(path, data, mode)
            if after is None:
                unlink(self.paths.receipt)
            else:
                write(self.paths.receipt, encoded(after), 0o600, replace=before is not None)
        finally:
            self.recover()

    def check_destinations(self, old, new):
        for path, checksum in new.items():
            safe(path)
            if path in old and old[path] != checksum:
                raise Failure("manifest", path)
            if path not in old and present(path):
                raise Failure("conflict", path)
