"""Launch the MIXU desktop application."""

import argparse
import logging
from pathlib import Path
import signal
import sys

from PyQt6.QtCore import QLockFile, QSettings, QStandardPaths
from PyQt6.QtWidgets import QApplication, QMessageBox

from mini_host import HostEngine
from mini_host.wlan import read_expectations

from . import APP_ID, PRODUCT
from .controller import Controller
from .locale import language_code, tr


def application():
    app = QApplication([sys.argv[0]])
    app.setApplicationName("CyberlinkMini")
    app.setOrganizationName("MIXU")
    app.setApplicationDisplayName(PRODUCT)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)
    app.setQuitLockEnabled(False)
    return app


def instance_lock():
    runtime = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
    directory = Path(runtime) if runtime else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = QLockFile(str(directory / (APP_ID + ".lock")))
    lock.setStaleLockTime(0)
    return lock


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-wlan", metavar="JSON", help="explicit local WLAN expectations for comparison only")
    args = parser.parse_args(argv)
    try:
        expected = read_expectations(args.expected_wlan)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    app = application()
    settings = QSettings()
    language = language_code(settings.value("language", "de"))
    lock = instance_lock()
    if not lock.tryLock(0):
        print(tr(language, "already_running"), file=sys.stderr)
        return 2
    try:
        try:
            controller = Controller(app, engine=HostEngine(expected_wlan=expected), settings=settings)
        except Exception:
            logging.exception("MINI initialization failed")
            QMessageBox.critical(None, PRODUCT, tr(language, "startup_failed"))
            return 1
        signal.signal(signal.SIGINT, lambda *_: controller.begin_shutdown())
        signal.signal(signal.SIGTERM, lambda *_: controller.begin_shutdown())
        return app.exec()
    finally:
        lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())
