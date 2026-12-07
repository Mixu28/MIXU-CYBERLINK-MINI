"""Start the registered release with the per-user maintenance lock held."""

import fcntl
import json
import os
from pathlib import Path
import re


def xdg(variable, fallback):
    setting = Path(os.environ.get(variable, ""))
    return (setting if setting.is_absolute() else Path.home() / fallback).resolve()


def launch():
    root = Path(__file__).resolve().parent
    state = xdg("XDG_STATE_HOME", ".local/state")
    config = xdg("XDG_CONFIG_HOME", ".config") / "mixu-cyberlink-mini"
    runtime = xdg("XDG_RUNTIME_DIR", ".local/state")
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = os.open(runtime / ".org.mixu.cyberlinkmini.deploy.lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return 2
    os.set_inheritable(lock, True)
    if (root / "transaction.json").exists():
        return 2
    registry = json.loads((root / "installation.json").read_text(encoding="utf-8"))
    slot = registry["active"]
    if registry["product"] != "org.mixu.cyberlinkmini" or not re.fullmatch(r"[0-9.]+-[a-f0-9]{16}", slot):
        return 2
    release = root / "releases" / slot
    log = state / "mixu-cyberlink-mini/logs"
    log.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = log / "app.log"
    if file.exists() and not file.is_symlink() and file.stat().st_size >= 2 * 1024 * 1024:
        file.replace(file.with_suffix(".log.1"))
    fd = os.open(file, os.O_CREAT | os.O_NOFOLLOW | os.O_APPEND | os.O_WRONLY, 0o600)
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    os.close(fd)
    os.environ["XDG_CONFIG_HOME"] = str(config / "runtime")
    os.environ.pop("PYTHONPATH", None)
    os.environ["PYTHONNOUSERSITE"] = "1"
    os.chdir(release)
    os.execv("/usr/bin/python3", ["/usr/bin/python3", "-B", "-m", "mini_desktop"])


if __name__ == "__main__":
    raise SystemExit(launch())
