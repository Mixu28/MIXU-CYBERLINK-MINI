"""MIXU CYBERLINK - Portable application paths."""

import os
from pathlib import Path

APP_NAME = "mixu-cyberlink"

APP_ROOT = Path(__file__).resolve().parent.parent

HOME = Path.home()

CONFIG_DIR = Path(
    os.environ.get("XDG_CONFIG_HOME") or HOME / ".config"
) / APP_NAME

STATE_DIR = Path(
    os.environ.get("XDG_STATE_HOME") or HOME / ".local/state"
) / APP_NAME

DATA_DIR = Path(
    os.environ.get("XDG_DATA_HOME") or HOME / ".local/share"
) / APP_NAME

LOG_DIR = STATE_DIR / "logs"
ARCHIVE_DIR = STATE_DIR / "archives"
REPORT_DIR = STATE_DIR / "reports"

ASSET_DIR = APP_ROOT / "assets"
LOCALE_DIR = APP_ROOT / "locales"

VERSION_FILE = APP_ROOT / "VERSION"
CHANGELOG_FILE = APP_ROOT / "CHANGELOG.md"

SETTINGS_FILE = CONFIG_DIR / "settings.json"

ROOT_HELPER = Path(
    "/usr/local/bin/mixu-cyberlink-control"
)

USB_APPROVAL_FILE = Path(
    "/etc/mixu-wifi-v3/approved-usb"
)


def get_version():

    return VERSION_FILE.read_text(
        encoding="utf-8"
    ).strip()


def initialize_user_dirs():

    for directory in (
        CONFIG_DIR,
        STATE_DIR,
        DATA_DIR,
        LOG_DIR,
        ARCHIVE_DIR,
        REPORT_DIR
    ):
        directory.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True
        )
