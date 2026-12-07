"""Own application lifecycle, settings and the one MINI03 engine."""

from collections import deque
from concurrent.futures import Future
import logging
import threading
import time

from PyQt6.QtCore import QEvent, QObject, QSettings, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
                             QListWidget, QMenu, QMessageBox, QSpinBox, QSystemTrayIcon, QVBoxLayout)

from mini_host import HostEngine
from mini_web.server import LocalWeb, PORT

from . import PRODUCT
from .art import ICON, Scene, SceneWindow, register_fonts
from .dashboard import Dashboard, STYLE
from .flags import Flags
from .locale import SUPPORTED, language_code, status_text, tr

LOG = logging.getLogger(__name__)


class Controller(QObject):
    web_command = pyqtSignal(str)

    def __init__(self, app, *, engine=None, settings=None, shutdown_actions=(),
                 web_port=PORT, browser_open=QDesktopServices.openUrl):
        super().__init__(app)
        self.app = app
        self.settings = settings if settings is not None else QSettings()
        self.language = language_code(self.settings.value("language", "de"))
        self.closing = False
        self.shutdown_complete = False
        self.last_input = time.monotonic()
        self.window = self.saver = self.tray = self.tray_menu = None
        self.settings_dialog = self.exit_dialog = self.device_dialog = self.notice = None
        self.stop_worker = self.stop_result = None
        # Additional app-owned components can provide bounded stop() -> bool callables.
        self.shutdown_actions = deque(shutdown_actions)
        self.operation = None
        self.steps = set()
        self.init_label = "starting_ui"
        self.steps.add("configuration")
        register_fonts()
        self.scene = Scene()
        self.steps.add("art")
        self.init_label = "assets_ready"
        self.engine = engine if engine is not None else HostEngine()
        self.browser_open = browser_open
        self.web_slot = threading.BoundedSemaphore()
        self.web = LocalWeb(self.engine, self.submit_web_action, web_port)
        self.web_command.connect(self.apply_web_action, Qt.ConnectionType.QueuedConnection)
        self.engine.snapshot()
        self.steps.add("engine")
        self.init_label = "engine_ready"
        self.icon = QIcon(str(ICON))
        app.setWindowIcon(self.icon)
        self.intro = SceneWindow(self.scene, language=self.language,
                                 status=lambda: tr(self.language, self.init_label))
        self.intro.setWindowTitle(PRODUCT)
        area = app.primaryScreen().availableGeometry()
        width = min(1366, round(area.width() * .92), round(area.height() * .88 * 16 / 9))
        self.intro.resize(width, round(width * 9 / 16))
        self.intro.move(area.center() - self.intro.rect().center())
        self.intro.finished_intro.connect(self.show_main)
        self.intro.progress = round(len(self.steps) * 100 / 5)
        self.stop_poll = QTimer(self, interval=40)
        self.stop_poll.timeout.connect(self.finish_operation)
        self.stop_retry = QTimer(self, interval=250, singleShot=True)
        self.stop_retry.timeout.connect(self.retry_shutdown)
        self.inactivity = QTimer(self, interval=1000)
        self.inactivity.timeout.connect(self.check_inactivity)
        self.inactivity.start()
        self.pulse = QTimer(self, interval=500)
        self.pulse.timeout.connect(self.sync_window)
        self.pulse.start()
        app.installEventFilter(self)
        self.intro.show()
        QTimer.singleShot(0, self.build_window)

    def build_window(self):
        if self.closing:
            return
        self.window = Dashboard(self.scene, self.engine, self.language)
        self.window.setWindowIcon(self.icon)
        self.window.start_requested.connect(self.start_engine)
        self.window.device_requested.connect(self.show_devices)
        self.window.stop_requested.connect(self.stop_engine)
        self.window.settings_requested.connect(self.show_settings)
        self.window.saver_requested.connect(self.show_saver)
        self.window.quit_requested.connect(self.request_exit)
        self.window.language_requested.connect(self.set_language)
        self.window.web_requested.connect(self.open_web)
        self.window.minimize_requested.connect(self.minimize)
        self.window.window_state_changed.connect(self.sync_window)
        geometry = self.settings.value("geometry")
        if geometry:
            self.window.restoreGeometry(geometry)
        self.steps.add("views")
        self.intro.progress = round(len(self.steps) * 100 / 5)
        self.ensure_tray()
        self.apply_settings()
        self.steps.add("controls")
        self.intro.progress = round(len(self.steps) * 100 / 5)
        self.init_label = "desktop_ready"

    def show_main(self):
        if self.window is None or self.closing:
            return
        self.show_saved_window()

    def show_saved_window(self):
        if self.window is None or self.closing:
            return
        self.last_input = time.monotonic()
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()
        self.sync_window()

    def ensure_tray(self):
        if self.tray is None and self.window is not None and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.icon, self)
            self.tray.setToolTip(PRODUCT)
            self.tray.activated.connect(self.tray_activated)
            self.refresh_tray_menu()
            self.tray.show()

    def refresh_tray_menu(self):
        if self.tray is None:
            return
        old = self.tray_menu
        self.tray_menu = QMenu(self.window)
        self.tray_menu.addAction(tr(self.language, "restore"), self.show_saved_window)
        self.tray_menu.addAction(tr(self.language, "quit"), self.request_exit)
        self.tray.setContextMenu(self.tray_menu)
        if old is not None:
            old.deleteLater()

    def tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_saved_window()

    def minimize(self):
        if self.tray is not None and self.settings.value("tray", False, bool):
            self.window.hide()
        else:
            self.window.showMinimized()
        self.sync_window()

    def sync_window(self):
        if self.window is None or self.closing:
            return
        self.ensure_tray()
        minimized = self.window.isMinimized()
        if minimized and self.window.isVisible() and self.tray is not None and self.settings.value("tray", False, bool):
            self.window.hide()
        handle = self.window.windowHandle()
        visible = (self.window.isVisible() and not minimized and self.saver is None
                   and (handle is None or handle.isExposed()))
        self.window.logo.active = visible
        self.window.logo.sync()
        if visible and not self.window.timer.isActive():
            self.window.refresh()
            self.window.timer.start()
        elif not visible:
            self.window.timer.stop()

    def start_engine(self):
        if not self.closing:
            self.engine.start()
            self.window.refresh()

    def show_devices(self):
        if self.closing or self.device_dialog is not None:
            return
        language = self.language
        dialog = self.device_dialog = QDialog(self.window)
        dialog.setStyleSheet(STYLE)
        dialog.setWindowTitle(tr(language, "select_device"))
        dialog.resize(510, 250)
        layout = QVBoxLayout(dialog)
        prompt = QLabel(tr(language, "select_device_help"))
        prompt.setWordWrap(True)
        layout.addWidget(prompt)
        listing = QListWidget()
        layout.addWidget(listing)
        candidates = self.engine.candidates()
        for device in candidates:
            product = " / ".join(part for part in (device.manufacturer, device.product) if part)
            layout_port = device.usb_path.rsplit("/", 1)[-1]
            listing.addItem(f"{product or tr(language, 'unknown')}\n"
                            f"{tr(language, 'port')} {layout_port}  ·  {device.tty}")
        if not candidates:
            prompt.setText(tr(language, "device_no_candidates"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        confirm = buttons.button(QDialogButtonBox.StandardButton.Ok)
        confirm.setText(tr(language, "confirm_device"))
        confirm.setEnabled(False)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr(language, "cancel"))
        layout.addWidget(buttons)
        listing.itemSelectionChanged.connect(lambda: confirm.setEnabled(bool(listing.selectedItems())))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setFocus()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        def finish(result):
            row = listing.currentRow()
            self.device_dialog = None
            if not self.closing and result == QDialog.DialogCode.Accepted and listing.selectedItems():
                if not self.engine.approve_device(candidates[row]):
                    self.show_notice(tr(language, "device_changed"))
                self.window.refresh()
            dialog.deleteLater()

        dialog.finished.connect(finish)
        dialog.open()

    def submit_web_action(self, action):
        if not self.web_slot.acquire(blocking=False):
            return False
        self.web_command.emit(action)
        return True

    def apply_web_action(self, action):
        try:
            if not self.closing:
                phase = self.engine.snapshot()["engine_state"]
                if action == "start" and phase in {"stopped", "error"} and not self.window.stopping:
                    self.start_engine()
                elif action == "stop" and phase in {"starting", "running"}:
                    self.stop_engine()
        finally:
            self.web_slot.release()

    def open_web(self):
        if self.closing:
            return
        first = self.web.server is None
        try:
            url = self.web.start(self.language)
        except OSError:
            message = tr(self.language, "web_bind").replace("{port}", str(self.web.port))
            self.show_notice(message)
            return
        if first:
            self.shutdown_actions.appendleft(self.web.stop)
        self.window.web_address.setText(url)
        self.window.web_address.show()
        if not self.browser_open(QUrl(url)):
            self.show_notice(tr(self.language, "web_browser") + "\n" + url)

    def stop_engine(self):
        if self.stop_worker is not None:
            return
        if self.window:
            self.window.stopping = True
            self.window.refresh()
        self.run_operation("host", self.engine.stop)

    def run_operation(self, name, stop):
        result = Future()

        def worker():
            try:
                result.set_result(stop())
            except Exception as exc:
                result.set_exception(exc)

        self.operation, self.stop_result = name, result
        self.stop_worker = threading.Thread(target=worker, name="mini04-stop")
        self.stop_worker.start()
        self.stop_poll.start()

    def finish_operation(self):
        if self.stop_worker.is_alive():
            return
        self.stop_worker.join()
        self.stop_worker = None
        self.stop_poll.stop()
        try:
            ok = self.stop_result.result()
        except Exception:
            LOG.exception("MINI stop operation failed: %s", self.operation)
            ok = False
        self.stop_result = None
        if self.window:
            self.window.stopping = False
            if not self.closing:
                self.window.refresh()
        if self.closing:
            if self.operation == "component" and ok:
                self.shutdown_actions.popleft()
            if ok:
                self.finish_shutdown()
            else:
                # Retry bounded shutdown operations without claiming the app stopped.
                self.stop_retry.start()
        elif not ok:
            self.show_notice(tr(self.language, "stop_pending"))

    def show_notice(self, message):
        if self.notice is not None:
            self.notice.close()
        self.notice = QMessageBox(QMessageBox.Icon.Warning, PRODUCT, message, QMessageBox.StandardButton.Close, self.window)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setStyleSheet(STYLE)
        self.notice.button(QMessageBox.StandardButton.Close).setText(tr(self.language, "close"))
        self.notice.finished.connect(self.clear_notice)
        self.notice.open()

    def clear_notice(self):
        notice, self.notice = self.notice, None
        if notice is not None:
            notice.deleteLater()

    def request_exit(self):
        if self.closing:
            return
        if self.exit_dialog is not None:
            self.exit_dialog.raise_()
            self.exit_dialog.activateWindow()
            return
        parent = self.saver or self.settings_dialog or self.notice or self.window or self.intro
        if not parent.isVisible():
            self.show_saved_window()
        dialog = QMessageBox(QMessageBox.Icon.Question, tr(self.language, "exit_title"),
                             tr(self.language, "exit_question"), QMessageBox.StandardButton.NoButton, parent)
        dialog.setStyleSheet(STYLE)
        confirm = dialog.addButton(tr(self.language, "quit"), QMessageBox.ButtonRole.AcceptRole)
        confirm.setObjectName("exit")
        cancel = dialog.addButton(tr(self.language, "cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.finished.connect(self.exit_answered)
        self.exit_dialog = dialog
        dialog.open()

    def exit_answered(self):
        dialog, self.exit_dialog = self.exit_dialog, None
        if dialog is None:
            return
        button = dialog.clickedButton()
        confirmed = button is not None and dialog.buttonRole(button) == QMessageBox.ButtonRole.AcceptRole
        dialog.deleteLater()
        if confirmed:
            self.begin_shutdown()

    def begin_shutdown(self):
        if self.closing:
            return
        self.closing = True
        self.web.seal()
        self.inactivity.stop()
        self.pulse.stop()
        self.intro.close()
        for dialog in (self.exit_dialog, self.settings_dialog, self.device_dialog, self.notice):
            if dialog is not None:
                dialog.reject()
        if self.saver is not None:
            self.saver.close()
        if self.window is not None:
            self.settings.setValue("geometry", self.window.saveGeometry())
            self.window.timer.stop()
            self.window.logo.active = False
            self.window.logo.sync()
            self.window.allow_close = True
            self.window.close()
        self.settings.sync()
        if self.tray is not None:
            self.tray.hide()
            self.tray.setContextMenu(None)
            self.tray.deleteLater()
            self.tray, menu = None, self.tray_menu
            self.tray_menu = None
            if menu is not None:
                menu.deleteLater()
        self.stop_engine()

    def finish_shutdown(self):
        if self.shutdown_actions:
            self.run_operation("component", self.shutdown_actions[0])
        else:
            self.stop_retry.stop()
            self.shutdown_complete = True
            self.app.removeEventFilter(self)
            self.app.quit()

    def retry_shutdown(self):
        if self.operation == "component":
            self.finish_shutdown()
        else:
            self.stop_engine()

    def apply_settings(self):
        self.window.language = self.language
        self.window.logo.enabled = self.settings.value("logo", True, bool)
        self.window.logo.speed = self.settings.value("speed", 1.0, float)
        self.window.logo.sync()
        self.window.retranslate()
        self.refresh_tray_menu()
        self.last_input = time.monotonic()

    def show_settings(self):
        if self.closing or self.settings_dialog is not None:
            return
        dialog = QDialog(self.window)
        self.settings_dialog = dialog
        dialog.setStyleSheet(STYLE)
        dialog.setWindowTitle(tr(self.language, "settings"))
        box = QFormLayout(dialog)
        lang = Flags()
        lang.retranslate(self.language)
        logo = QCheckBox()
        logo.setChecked(self.settings.value("logo", True, bool))
        rate = QDoubleSpinBox()
        rate.setRange(.25, 3.0)
        rate.setSingleStep(.25)
        rate.setSuffix(" ×")
        rate.setValue(self.settings.value("speed", 1.0, float))
        saver = QSpinBox()
        saver.setRange(0, 120)
        saver.setSpecialValueText(tr(self.language, "manual"))
        saver.setSuffix(tr(self.language, "minutes"))
        saver.setValue(self.settings.value("saver_after", 0, int))
        tray = QCheckBox()
        tray.setEnabled(self.tray is not None)
        tray.setChecked(self.settings.value("tray", False, bool))
        if self.tray is None:
            tray.setToolTip(tr(self.language, "tray_unavailable"))
        fields = (("language", lang), ("logo_animation", logo), ("logo_speed", rate),
                  ("saver_delay", saver), ("tray", tray))
        for key, widget in fields:
            box.addRow(tr(self.language, key), widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr(self.language, "close"))
        buttons.rejected.connect(dialog.reject)
        box.addRow(buttons)
        def set_dialog_language(code):
            self.set_language(code)
            lang.retranslate(self.language)
            dialog.setWindowTitle(tr(self.language, "settings"))
            for key, widget in fields:
                box.labelForField(widget).setText(tr(self.language, key))
            saver.setSpecialValueText(tr(self.language, "manual"))
            saver.setSuffix(tr(self.language, "minutes"))
            buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr(self.language, "close"))
            if self.tray is None:
                tray.setToolTip(tr(self.language, "tray_unavailable"))

        lang.selected.connect(set_dialog_language)
        logo.toggled.connect(lambda value: self.save_option("logo", value))
        rate.valueChanged.connect(lambda value: self.save_option("speed", value))
        saver.valueChanged.connect(lambda value: self.save_option("saver_after", value))
        tray.toggled.connect(lambda value: self.save_option("tray", value))
        dialog.finished.connect(self.settings_closed)
        dialog.open()

    def settings_closed(self):
        dialog, self.settings_dialog = self.settings_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def set_language(self, code):
        if code in SUPPORTED:
            self.save_option("language", code)

    def save_option(self, key, value):
        self.settings.setValue(key, value)
        if key == "language":
            self.language = value
            self.settings.sync()
            if self.saver is not None:
                self.saver.language = value
                self.saver.setWindowTitle(tr(value, "screensaver"))
                self.saver.update()
        self.apply_settings()

    def show_saver(self, *, fullscreen=True):
        if self.saver is not None or self.window is None or self.closing:
            return
        self.saver = SceneWindow(self.scene, language=self.language, saver=True, status=self.saver_status, parent=self.window)
        self.saver.setWindowTitle(tr(self.language, "screensaver"))
        self.saver.setModal(True)
        self.saver.finished.connect(self.saver_closed)
        if fullscreen:
            self.saver.showFullScreen()
        else:
            self.saver.resize(self.window.size())
            self.saver.show()
        self.saver.activateWindow()
        self.sync_window()

    def saver_status(self):
        snapshot = self.engine.snapshot()
        host = status_text(self.language, snapshot["host_status"])
        usb = status_text(self.language, snapshot["usb_state"])
        return f"{tr(self.language, 'host').upper()}  {host.upper()}  ·  USB  {usb.upper()}"

    def saver_closed(self):
        current, self.saver = self.saver, None
        if current is not None:
            current.deleteLater()
        self.last_input = time.monotonic()
        self.sync_window()

    def check_inactivity(self):
        delay = self.settings.value("saver_after", 0, int) * 60
        if (delay > 0 and self.window and self.window.isActiveWindow() and not self.window.isMinimized()
                and time.monotonic() - self.last_input >= delay):
            self.show_saver()

    def eventFilter(self, obj, event):
        if obj is self.app and event.type() == QEvent.Type.Quit and not self.shutdown_complete:
            if not self.closing:
                QTimer.singleShot(0, self.begin_shutdown)
            return True
        if self.closing:
            return False
        if (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Q
                and event.modifiers() == Qt.KeyboardModifier.ControlModifier):
            if not event.isAutoRepeat():
                self.request_exit()
            return True
        if event.type() in {QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove,
                            QEvent.Type.Wheel, QEvent.Type.TouchBegin}:
            self.last_input = time.monotonic()
        return False
