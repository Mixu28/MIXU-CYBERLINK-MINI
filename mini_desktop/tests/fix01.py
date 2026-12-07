"""Verify FIX01 in real subprocesses under a KDE session with the MINI dongle."""

import ast
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from types import SimpleNamespace

from PyQt6.QtCore import QDate, QLocale, QSettings, Qt, QTimer
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox

from mini_host import HostEngine
from mini_host.transport import discover

from mini_desktop.__main__ import application, instance_lock
from mini_desktop.art import REFERENCE, font
from mini_desktop.controller import Controller
from mini_desktop.flags import Flags, flag_image
from mini_desktop.locale import CATALOG, REGIONS, SUPPORTED, load_catalog, status_text, tr
from mini_desktop.tests.verify import LEFT, wait_for


CASES = ("stopped-cancel", "active", "reconnect", "saver", "window-x")


def verify_catalog(settings_path):
    class ReferenceImage:
        def __init__(self, *, master, width, height):
            self.rows = []

        def put(self, row, *, to):
            self.rows.append(row.strip("{}").lower().split())

    reference = REFERENCE / "gui/language_switch.py"
    parsed = ast.parse(reference.read_text(encoding="utf-8-sig"))
    make_flag = next(node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name == "make_flag")
    namespace = {"tk": SimpleNamespace(PhotoImage=ReferenceImage)}
    exec(compile(ast.Module(body=[make_flag], type_ignores=[]), str(reference), "exec"), namespace)
    for code in SUPPORTED:
        image = flag_image(code)
        expected = namespace["make_flag"](None, code).rows
        assert all(image.pixelColor(x, y).name() == color for y, row in enumerate(expected) for x, color in enumerate(row))
    for path in Path("mini_desktop").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "tr":
                    index = 1
                elif isinstance(node.func, ast.Attribute) and node.func.attr == "translate":
                    index = 0
                else:
                    continue
                key = node.args[index]
                if isinstance(key, ast.Constant):
                    assert key.value in CATALOG, (path, node.lineno, key.value)
    broken = settings_path.with_suffix(".json")
    broken.write_text('{"quit":{"de":"x","en":"y"}}', encoding="utf-8")
    try:
        load_catalog(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing Polish key accepted")
    assert status_text("pl", "Vendor: Generic") == "Vendor: Generic"
    assert all(QFontMetrics(font(13)).inFont(letter) for letter in "ąćęłńóśźż")
    saturday = QDate(2026, 12, 5)
    assert [QLocale(REGIONS[code]).toString(saturday, "dddd").casefold() for code in SUPPORTED] == [
        "samstag", "saturday", "sobota"]
    print(f"PASS {len(CATALOG)} keys × 3, 1920 flag pixels, Polish glyphs and localized weekdays", flush=True)


def answer(controller, accept):
    dialog = controller.exit_dialog
    assert dialog is not None
    assert dialog.windowTitle() == tr(controller.language, "exit_title")
    assert dialog.text() == tr(controller.language, "exit_question")
    role = QMessageBox.ButtonRole.AcceptRole if accept else QMessageBox.ButtonRole.RejectRole
    button = next(item for item in dialog.buttons() if dialog.buttonRole(item) == role)
    assert button.text() == tr(controller.language, "quit" if accept else "cancel")
    QTest.mouseClick(button, LEFT)


def run_case(case, app, lock, settings_path):
    settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
    gate = threading.Event()
    gate.set()
    checks = []
    hook_calls = []
    assert discover() is not None

    def discover_dongle():
        checks.append(gate.is_set())
        return discover() if gate.is_set() else None

    def extra_shutdown():
        hook_calls.append(True)
        return len(hook_calls) == 2

    engine = HostEngine(discover_device=discover_dongle)
    controller = Controller(app, engine=engine, settings=settings, shutdown_actions=(extra_shutdown,))
    saved = []
    errors = []

    def exercise():
        try:
            wait_for(lambda: controller.window is not None)
            if case == "stopped-cancel":
                wait_for(controller.window.isVisible, 12)
            else:
                # The full ten-second startup is covered by the first real process.
                controller.intro.hide()
                controller.show_main()
            window = controller.window
            wait_for(window.isVisible)
            window.resize(780, 500)
            if case == "stopped-cancel":
                verify_catalog(settings_path)
                for code in ("en", "pl", "de", "pl"):
                    QTest.mouseClick(window.flags.buttons[code], LEFT)
                    assert controller.language == code and window.exit_button.text() == tr(code, "quit")
                    for index, key in enumerate(("system", "wlan", "sdr", "usb", "bluetooth", "alerts")):
                        QTest.mouseClick(window.nav[index], LEFT)
                        assert tr(code, key).upper() in window.nav[index].text()
                    assert window.rect().contains(window.exit_button.mapTo(window, window.exit_button.rect().bottomRight()))
                    QTest.mouseClick(window.exit_button, LEFT)
                    answer(controller, False)
                    assert window.isVisible() and not controller.closing
                QTest.mouseClick(window.settings_button, LEFT)
                dialog = controller.settings_dialog
                assert dialog is not None
                flags = dialog.findChild(Flags)
                QTest.mouseClick(flags.buttons["en"], LEFT)
                assert dialog.windowTitle() == "Settings"
                QTest.mouseClick(flags.buttons["pl"], LEFT)
                assert dialog.windowTitle() == "Ustawienia"
                dialog.reject()
            else:
                assert controller.language == "pl" and window.exit_button.text() == "ZAKOŃCZ"

            if case in {"active", "reconnect", "saver"}:
                QTest.mouseClick(window.start_button, LEFT)
                wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 1)
                if case == "active":
                    QTest.mouseClick(window.exit_button, LEFT)
                    answer(controller, False)
                    assert window.isVisible() and engine.snapshot()["engine_state"] == "running"
                    QTest.mouseClick(window.stop_button, LEFT)
                    wait_for(lambda: engine.snapshot()["engine_state"] == "stopped" and window.start_button.isEnabled())
                    assert window.isVisible() and not hook_calls
                    QTest.mouseClick(window.start_button, LEFT)
                    wait_for(lambda: engine.snapshot()["transport"]["frames_written"] >= 1)
                if case == "reconnect":
                    gate.clear()
                    wait_for(lambda: engine.snapshot()["usb_state"] == "lost" and checks.count(False) >= 2)

            if case == "saver":
                QTest.mouseClick(window.screensaver_button, LEFT)
                wait_for(lambda: controller.saver is not None and controller.saver.isFullScreen())
                assert controller.saver.language == "pl" and controller.saver.timer.isActive()
                QTest.keyClick(controller.saver, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier)
            elif case == "window-x":
                window.close()
                answer(controller, False)
                assert window.isVisible()
                window.close()
            else:
                QTest.mouseClick(window.exit_button, LEFT)
            saved.append(engine.snapshot()["transport"]["frames_written"])
            answer(controller, True)
        except Exception:
            errors.append(traceback.format_exc())
            controller.begin_shutdown()

    QTimer.singleShot(0, exercise)
    assert app.exec() == 0
    assert not errors, "\n".join(errors)
    assert controller.closing and engine.snapshot()["engine_state"] == "stopped"
    assert saved and engine.snapshot()["transport"]["frames_written"] == saved[0]
    assert controller.saver is None and controller.tray is None and controller.stop_worker is None, (
        controller.saver, controller.tray, controller.stop_worker, hook_calls, controller.operation,
        app.quitOnLastWindowClosed())
    assert not any(widget.isVisible() for widget in app.topLevelWidgets())
    assert not any(thread.name in ("mini04-stop", "mini-host-engine") for thread in threading.enumerate())
    assert not any(timer.isActive() for timer in (controller.inactivity, controller.pulse, controller.stop_poll,
                                                 controller.stop_retry, controller.intro.timer,
                                                 controller.window.timer, controller.window.logo.timer))
    assert len(hook_calls) == 2
    assert controller.settings.status() == QSettings.Status.NoError
    assert settings.value("language") == "pl"
    print(f"PASS {case}: confirmed exit, stopped timers and threads, saved PL, bounded hook retry", flush=True)


def port_free(device):
    result = subprocess.run(["fuser", device.tty], capture_output=True, timeout=5)
    assert result.returncode == 1 and not result.stdout, (result.stdout, result.stderr)


def main():
    if len(sys.argv) > 1:
        app = application()
        lock = instance_lock()
        assert lock.tryLock(0)
        try:
            run_case(sys.argv[1], app, lock, Path(sys.argv[2]))
        finally:
            lock.unlock()
        return
    device = discover()
    assert device is not None
    with tempfile.TemporaryDirectory() as folder:
        settings = str(Path(folder) / "settings.ini")
        for case in CASES:
            port_free(device)
            subprocess.run([sys.executable, "-B", "-m", __spec__.name, case, settings], check=True, timeout=35)
            port_free(device)
        time.sleep(5.2)
        port_free(device)
    print("PASS five processes exited, subsequent starts acquired lock, USB free past 5 s; display acknowledgement unavailable")


if __name__ == "__main__":
    main()
