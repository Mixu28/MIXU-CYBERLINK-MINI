"""Exercise the application on Parrot with the installed MINI03 engine and dongle."""

import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import threading
import time

from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox, QSystemTrayIcon

from mini_host import HostEngine
from mini_host.transport import discover

from mini_desktop.__main__ import application, instance_lock
from mini_desktop.controller import Controller
from mini_desktop.flags import Flags


MODULES = ("m1-system", "m2-wlan", "m3-sdr", "m4-usb", "m5-bluetooth", "m6-alert-center")
LEFT = Qt.MouseButton.LeftButton


def wait_for(predicate, seconds=8):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError(f"Timeout at test line {sys._getframe(1).f_lineno}")
        QTest.qWait(30)


def capture(widget, output, name):
    image = widget.grab()
    assert image.save(str(output / (name + ".png")))
    print(f"SCREEN {name} {image.width()}x{image.height()}", flush=True)


def measure_frames(scene):
    points = tuple(scene.paint_times)
    assert len(points) > 10
    return (len(points) - 1) / (points[-1] - points[0])


def cpu_seconds():
    return time.process_time()


def run(app, settings, output):
    gate = threading.Event()
    gate.set()
    actual = discover()
    assert actual is not None, "A physical dongle is required"
    engine = HostEngine(discover_device=lambda: discover() if gate.is_set() else None)
    before_intro = cpu_seconds()
    controller = Controller(app, engine=engine, settings=settings)
    try:
        QTest.qWait(3000)
        capture(controller.intro, output, "intro")
        wait_for(lambda: controller.window is not None and controller.window.isVisible(), 10)
        elapsed = controller.intro.elapsed()
        assert 10 <= elapsed < 11.5 and controller.intro.progress == 100
        print(f"INTRO {elapsed:.3f}s {measure_frames(controller.intro):.2f} FPS, CPU {cpu_seconds()-before_intro:.2f}s including preparation", flush=True)
        window = controller.window
        assert window.web_button.isEnabled() and window.start_button.isEnabled()
        duplicate = subprocess.run([sys.executable, "-B", "-m", "mini_desktop"], capture_output=True, timeout=8)
        assert duplicate.returncode == 2 and b"MIXU CYBERLINK MINI" in duplicate.stderr
        print("PASS application lock and available WebUI button", flush=True)

        def snapshot():
            return engine.snapshot()

        def frames():
            return snapshot()["transport"]["frames_written"]

        QTest.mouseClick(window.start_button, LEFT)
        wait_for(lambda: frames() >= 3)
        sample = snapshot()["sample"]
        assert snapshot()["usb_state"] == "connected" and sample["system"]["cpu_pct"] is not None
        assert snapshot()["transport"]["dongle_processing_confirmed"] is None
        print(f"LIVE {snapshot()['dongle']} CPU={sample['system']['cpu_pct']} RAM={sample['system']['ram_pct']} WLAN={len(sample['wlan']['adapters'])}", flush=True)
        start, start_cpu, first_frame = time.monotonic(), cpu_seconds(), frames()
        QTest.qWait(10000)
        elapsed = time.monotonic() - start
        print(f"DASHBOARD {elapsed:.2f}s, {frames()-first_frame} writes, CPU {(cpu_seconds()-start_cpu)*100/elapsed:.2f}% of one core, RSS {int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')/2**20:.1f} MiB", flush=True)
        for index, name in enumerate(MODULES):
            if index == 5:
                gate.clear()
                wait_for(lambda: snapshot()["usb_state"] == "lost")
                wait_for(lambda: snapshot()["transport"]["freshness"] == "STALE")
            QTest.mouseClick(window.nav[index], LEFT)
            assert window.pages.currentIndex() == index
            QTest.qWait(280)
            capture(window, output, name)
        gate.set()
        writes = frames()
        wait_for(lambda: snapshot()["usb_state"] == "connected" and frames() > writes)
        assert snapshot()["events"]
        print("PASS simulated USB discovery loss, warning and real-port reconnection", flush=True)

        QTest.mouseClick(window.settings_button, LEFT)
        settings_flags = controller.settings_dialog.findChild(Flags)
        QTest.mouseClick(settings_flags.buttons["en"], LEFT)
        assert controller.language == "en" and window.settings_button.text() == "Settings"
        controller.settings_dialog.reject()
        controller.save_option("language", "de")
        wait_for(window.logo.timer.isActive)
        controller.save_option("logo", False)
        assert not window.logo.timer.isActive()
        controller.save_option("speed", 2.0)
        controller.save_option("logo", True)
        assert window.logo.speed == 2.0 and window.logo.timer.isActive()
        print("PASS language selector and logo settings", flush=True)
        QTest.mouseClick(window.screensaver_button, LEFT)
        wait_for(lambda: controller.saver is not None and controller.saver.isFullScreen())
        writes = frames()
        saver_start, saver_cpu = time.monotonic(), cpu_seconds()
        QTest.qWait(3300)
        assert frames() >= writes + 2 and not window.logo.timer.isActive()
        capture(controller.saver, output, "screensaver")
        print(f"SAVER {measure_frames(controller.saver):.2f} FPS, CPU {(cpu_seconds()-saver_cpu)*100/(time.monotonic()-saver_start):.2f}% of one core", flush=True)
        QTest.keyClick(controller.saver, Qt.Key.Key_Escape)
        wait_for(lambda: controller.saver is None)
        QTest.mouseClick(window.screensaver_button, LEFT)
        QTest.mouseClick(controller.saver, LEFT)
        wait_for(lambda: controller.saver is None)
        print("PASS fullscreen saver, live writes, ESC and mouse exit", flush=True)

        window.resize(780, 500)
        QTest.qWait(300)
        assert all(w.isVisible() and window.rect().contains(w.mapTo(window, w.rect().bottomRight()))
                   for w in (window.start_button, window.stop_button, window.web_button, window.minimize_button, *window.nav))
        window.showMinimized()
        wait_for(lambda: not window.logo.timer.isActive() and not window.timer.isActive())
        controller.show_saved_window()
        wait_for(lambda: window.isVisible() and not window.isMinimized() and window.logo.timer.isActive())
        if controller.tray is not None:
            controller.save_option("tray", True)
            QTest.mouseClick(window.minimize_button, LEFT)
            wait_for(lambda: not window.isVisible())
            controller.tray_activated(QSystemTrayIcon.ActivationReason.Trigger)
            wait_for(window.isVisible)
            print("PASS tray availability, hide and restore action", flush=True)
        else:
            print("NOT TESTED tray unavailable", flush=True)
        QTest.mouseClick(window.stop_button, LEFT)
        wait_for(lambda: snapshot()["engine_state"] == "stopped" and window.start_button.isEnabled())
        QTest.mouseClick(window.start_button, LEFT)
        wait_for(lambda: snapshot()["usb_state"] == "connected")
        window.close()
        dialog = controller.exit_dialog
        answer = next(button for button in dialog.buttons() if dialog.buttonRole(button) == QMessageBox.ButtonRole.AcceptRole)
        QTest.mouseClick(answer, LEFT)
        wait_for(lambda: controller.closing and controller.stop_worker is None and snapshot()["engine_state"] == "stopped")
        print(f"PASS stop, restart and clean close; peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.1f} MiB", flush=True)
    finally:
        engine.stop()


def main():
    output = Path(sys.argv[1])
    output.mkdir(exist_ok=True, parents=True)
    app = application()
    lock = instance_lock()
    assert lock.tryLock(0), "Desktop is already running"
    print(f"PLATFORM {app.platformName()} SCREEN {app.primaryScreen().size()}", flush=True)
    try:
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / "settings.ini"), QSettings.Format.IniFormat)
            run(app, settings, output)
    finally:
        lock.unlock()


if __name__ == "__main__":
    main()
