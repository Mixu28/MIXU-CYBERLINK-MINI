"""Verify local approval and shared WebUI status with synthetic attachments."""

from contextlib import nullcontext
from pathlib import Path
import json
import sys
import tempfile
import time
from urllib.request import urlopen

from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QDialogButtonBox, QListWidget

from mini_desktop.__main__ import application
from mini_desktop.controller import Controller
from mini_desktop.locale import tr
from mini_host import HostEngine
from mini_host.tests.test_engine import CollectorFixture, Port
from mini_host.transport import Dongle


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        QTest.qWait(20)
        if predicate():
            return
    raise AssertionError("Expected state not reached")


def main():
    first = Dongle("/dev/ttyACM4", "/sys/devices/test/1-4", "USB Serial/JTAG (fixture)",
                   None, None, None, 1, manufacturer="Espressif (fixture)")
    second = Dongle("/dev/ttyACM5", "/sys/devices/test/1-5", "USB Serial/JTAG (second fixture)",
                    None, None, None, 2)
    attached, opened = [], []

    def open_fixture(device):
        opened.append((device, Port()))
        return opened[-1][1]

    app = application()
    engine = HostEngine(interval=.1, discover_devices=lambda: tuple(attached),
                        serial_factory=open_fixture, collector_factory=CollectorFixture, lock_factory=nullcontext)
    with tempfile.TemporaryDirectory() as tmp:
        settings = QSettings(str(Path(tmp)/"test.ini"), QSettings.Format.IniFormat)
        controller = Controller(app, engine=engine, settings=settings, web_port=0, browser_open=lambda url: True)
        try:
            wait_for(lambda: controller.window is not None)
            controller.show_main()
            controller.start_engine()
            controller.open_web()
            url = controller.window.web_address.text() + "/api/state"

            def approval():
                with urlopen(url, timeout=2) as response:
                    return json.load(response)["snapshot"]["device_approval"]

            for language in ("de", "en", "pl"):
                controller.set_language(language)
                controller.show_devices()
                dialog = controller.device_dialog
                assert dialog.windowTitle() == tr(language, "select_device")
                assert dialog.findChild(QListWidget).count() == 0
                dialog.reject()
            assert approval() == "device_unapproved" and not opened
            controller.set_language("de")
            attached[:] = [first, second]
            controller.show_devices()
            dialog = controller.device_dialog
            listing = dialog.findChild(QListWidget)
            buttons = dialog.findChild(QDialogButtonBox)
            confirm = buttons.button(QDialogButtonBox.StandardButton.Ok)
            assert listing.count() == 2 and not confirm.isEnabled()
            listing.setCurrentRow(1)
            assert confirm.isEnabled()
            if len(sys.argv) > 1:
                QTest.qWait(100)
                assert dialog.grab().save(sys.argv[1])
            QTest.mouseClick(buttons.button(QDialogButtonBox.StandardButton.Cancel), Qt.MouseButton.LeftButton)
            assert approval() == "device_unapproved" and not opened
            controller.show_devices()
            dialog = controller.device_dialog
            listing = dialog.findChild(QListWidget)
            listing.setCurrentRow(0)
            confirm = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            wait_for(lambda: opened and opened[-1][1].lines)
            assert opened[0][0] == first
            assert approval() == "device_approved"
            attached.pop(0)
            wait_for(lambda: opened[0][1].closed)
            assert approval() == "device_reapproval"
            assert len(opened) == 1
            controller.window.refresh()
            assert controller.window.device_approval.text() == tr("de", "device_reapproval")
            controller.show_devices()
            dialog = controller.device_dialog
            listing = dialog.findChild(QListWidget)
            listing.setCurrentRow(0)
            confirm = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            wait_for(lambda: len(opened) == 2 and opened[1][1].lines)
            assert opened[1][0] == second and approval() == "device_approved"
        finally:
            controller.begin_shutdown()
            wait_for(lambda: controller.shutdown_complete)
        assert controller.web.server is None and all(port.closed for _, port in opened)
        assert engine.snapshot()["engine_state"] == "stopped"
    print("PASS synthetic desktop approval, cancel, hotplug, WebUI status and shutdown")


if __name__ == "__main__":
    main()
