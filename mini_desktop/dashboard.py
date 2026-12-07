"""Responsive, read-only views of the MINI03 HostEngine model."""

from collections import deque
from datetime import datetime
import math

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout,
                             QHeaderView, QLabel, QMainWindow, QPushButton, QScrollArea,
                             QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from . import PRODUCT
from .art import ALIGN, CYAN, LIME, MAGENTA, Logo, font
from .flags import Flags
from .locale import status_text, tr

MODULES = ("system", "wlan", "sdr", "usb", "bluetooth", "alerts")
STYLE = """
QWidget { background: #080f19; color: #e2e8f0; font-family: 'DejaVu Sans Mono'; font-size: 13px; }
QWidget#shell { background: #080f19; }
QFrame#mast { border: 1px solid #234455; border-left: 3px solid #00e5ff; background: #0c1822; }
QLabel { background: transparent; }
QLabel#brand { font-size: 24px; font-weight: bold; color: #e9f8f6; }
QLabel#subtitle { font-weight: bold; color: #b6ff00; }
QLabel#heading { font-size: 19px; font-weight: bold; color: #00e5ff; padding: 3px 0; }
QLabel#muted { color: #a4bbc8; }
QLabel#number { font-size: 21px; font-weight: bold; color: #b6ff00; }
QFrame#metric, QFrame#panel { border: 1px solid #234455; background: #101e2b; }
QPushButton, QComboBox { padding: 7px 10px; min-height: 18px; border: 1px solid #326477;
    background: #101e2b; color: #e2f4f4; }
QPushButton:hover, QComboBox:hover { border-color: #00e5ff; background: #183143; }
QPushButton:focus, QComboBox:focus { border-color: #b6ff00; }
QPushButton:disabled { color: #87949f; border-color: #344755; background: #101820; }
QPushButton#start:enabled { color: #b6ff00; border-color: #648d30; font-weight: bold; }
QPushButton#stop:enabled { color: #ff84d4; border-color: #9c447f; font-weight: bold; }
QPushButton#exit:enabled { color: #ff84d4; border-color: #9c447f; font-weight: bold; }
QPushButton#nav:checked { color: #00e5ff; border: 1px solid #00e5ff; border-bottom: 3px solid #00e5ff;
    background: #112b36; }
QTableWidget { background: #0d1822; alternate-background-color: #12212d; gridline-color: #1b3341;
    border: 1px solid #234455; selection-background-color: #274c55; }
QHeaderView::section { background: #112b36; color: #8befff; border: 0; border-right: 1px solid #234455;
    border-bottom: 1px solid #326477; padding: 6px; font-weight: bold; }
QScrollArea { border: 0; }
QScrollBar:vertical { width: 12px; background: #080f19; }
QScrollBar:horizontal { height: 12px; background: #080f19; }
QScrollBar::handle { background: #326477; min-width: 24px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
"""


def named(widget, name):
    widget.setObjectName(name)
    return widget


def label(value="", name=""):
    item = QLabel(value)
    if name:
        item.setObjectName(name)
    item.setTextFormat(Qt.TextFormat.PlainText)
    return item


def finite(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def speed(value):
    return f"{value / 1000:g} Mbit/s" if finite(value) else None


def duration(value, days_short):
    if not finite(value):
        return None
    days, seconds = divmod(int(value), 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, _ = divmod(seconds, 60)
    return f"{days} {days_short} {hours:02}:{minutes:02} h"


def local_time(value):
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%H:%M:%S")
    except (TypeError, ValueError):
        return None


class Table(QTableWidget):
    def __init__(self, min_height=96, compact=False, column_limits=None):
        super().__init__(0, 0)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(27)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setStretchLastSection(True)
        self.setMinimumHeight(min_height)
        self.compact = compact
        self.column_limits = column_limits or {}
        self._data = None

    def populate(self, headings, rows):
        if self._data == (headings, rows):
            return
        self._data = headings, rows
        self.setUpdatesEnabled(False)
        self.setColumnCount(len(headings))
        self.setHorizontalHeaderLabels(headings)
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                self.setItem(r, c, item)
        for column, width in self.column_limits.items():
            self.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            self.setColumnWidth(column, width)
        ceiling = 130 if self.compact else 365
        self.setMaximumHeight(min(ceiling, max(self.minimumHeight(), self.horizontalHeader().height() + 27 * len(rows) + 14)))
        self.setUpdatesEnabled(True)


class Plot(QWidget):
    def __init__(self, names, maximum=None):
        super().__init__()
        self.names, self.maximum, self.samples = names, maximum, []
        self.empty = ""
        self.setMinimumHeight(102)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_samples(self, rows):
        if rows != self.samples:
            self.samples = rows
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d1924"))
        p.setFont(font(11))
        bounds = QRectF(63, 23, max(10, self.width() - 81), self.height() - 58)
        values = [value for row in self.samples for value in row if finite(value)]
        peak = self.maximum or max(1, max(values, default=1))
        for index in range(5):
            y = bounds.bottom() - index * bounds.height() / 4
            p.setPen(QPen(QColor("#263f4c")))
            p.drawLine(QPointF(bounds.left(), y), QPointF(bounds.right(), y))
            p.setPen(QColor("#a4bbc8"))
            number = peak * index / 4
            p.drawText(QRectF(3, y - 10, 55, 20), int(ALIGN.AlignRight | ALIGN.AlignVCenter), f"{number:.3g}")
        if not values:
            p.setPen(QColor("#a4bbc8"))
            p.drawText(bounds, int(ALIGN.AlignCenter), self.empty)
        count = len(self.samples)
        for channel, color in enumerate((LIME, CYAN if self.maximum else MAGENTA)):
            p.setPen(QPen(color, 2))
            path = QPainterPath()
            previous = False
            for index, row in enumerate(self.samples):
                value = row[channel]
                if not finite(value):
                    previous = False
                    continue
                x = bounds.left() + bounds.width() * (60 - count + index) / 59
                y = bounds.bottom() - bounds.height() * min(value / peak, 1)
                point = QPointF(x, y)
                if previous:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
                    p.drawPoint(point)
                previous = True
            p.drawPath(path)
            p.drawText(65 + channel * 95, self.height() - 12, self.names[channel])


class Dashboard(QMainWindow):
    start_requested = pyqtSignal()
    device_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    saver_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    minimize_requested = pyqtSignal()
    window_state_changed = pyqtSignal()
    language_requested = pyqtSignal(str)
    web_requested = pyqtSignal()

    def __init__(self, scene, engine, language):
        super().__init__()
        self.setWindowTitle(PRODUCT)
        self.setMinimumSize(780, 500)
        self.resize(1150, 790)
        self.setStyleSheet(STYLE)
        self.scene, self.engine, self.language = scene, engine, language
        self.snapshot = {}
        self.last_sample = None
        self.wlan_history = {}
        self.selected = 0
        self.stopping = False
        self.allow_close = False
        self._build()
        self.retranslate()
        self.timer = QTimer(self, interval=250)
        self.timer.timeout.connect(self.refresh)

    def _build(self):
        shell = named(QWidget(), "shell")
        outer = QVBoxLayout(shell)
        outer.setContentsMargins(15, 13, 15, 12)
        outer.setSpacing(9)
        mast = named(QFrame(), "mast")
        banner = QHBoxLayout(mast)
        banner.setContentsMargins(10, 4, 12, 4)
        self.logo = Logo(self.scene.icon)
        banner.addWidget(self.logo)
        titling = QVBoxLayout()
        titling.setSpacing(3)
        titling.addStretch()
        titling.addWidget(label("MIXU CYBERLINK MINI", "brand"))
        titling.addWidget(label("V1.0 PROFESSIONAL", "subtitle"))
        titling.addStretch()
        banner.addLayout(titling, 1)
        link = QVBoxLayout()
        self.link = label("", "subtitle")
        self.link_port = label("", "muted")
        self.device_approval = label("", "muted")
        self.link.setAlignment(ALIGN.AlignRight)
        self.link_port.setAlignment(ALIGN.AlignRight)
        self.device_approval.setAlignment(ALIGN.AlignRight)
        link.addStretch()
        link.addWidget(self.link)
        link.addWidget(self.link_port)
        link.addWidget(self.device_approval)
        link.addStretch()
        banner.addLayout(link)
        outer.addWidget(mast)

        controls = QHBoxLayout()
        for attr, signal, name in (("select_device", self.device_requested, ""), ("start", self.start_requested, "start"), ("stop", self.stop_requested, "stop"),
                                   ("settings", self.settings_requested, ""), ("screensaver", self.saver_requested, "")):
            button = named(QPushButton(), name or attr)
            button.clicked.connect(lambda checked=False, target=signal: target.emit())
            setattr(self, attr + "_button", button)
            controls.addWidget(button)
        controls.addStretch()
        self.web_button = named(QPushButton(), "web")
        self.web_button.clicked.connect(lambda: self.web_requested.emit())
        controls.addWidget(self.web_button)
        self.minimize_button = QPushButton("−")
        self.minimize_button.setFixedWidth(36)
        self.minimize_button.clicked.connect(lambda: self.minimize_requested.emit())
        controls.addWidget(self.minimize_button)
        outer.addLayout(controls)

        self.metrics = {}
        overview = QHBoxLayout()
        for key in ("cpu", "ram", "temperature", "telemetry", "alerts"):
            card = named(QFrame(), "metric")
            layout = QVBoxLayout(card)
            layout.setContentsMargins(9, 6, 9, 7)
            name, number = label("", "muted"), label("", "number")
            layout.addWidget(name)
            layout.addWidget(number)
            self.metrics[key] = name, number
            overview.addWidget(card, 1)
        outer.addLayout(overview)
        nav = QHBoxLayout()
        self.nav = []
        for index, module in enumerate(MODULES):
            button = named(QPushButton(), "nav")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.switch(i))
            self.nav.append(button)
            nav.addWidget(button, 1)
        outer.addLayout(nav)

        self.pages = QStackedWidget()
        self.parts = []
        self.system_plot = Plot(("CPU %", "RAM %"), 100)
        self.wlan_plot = Plot(("RX", "TX"))
        self.wlan_select = QComboBox()
        self.wlan_select.currentIndexChanged.connect(self.render_wlan_plot)
        for index in range(6):
            page = QWidget()
            if index == 1:
                table = Table(min_height=76, compact=True, column_limits={2: 174})
            else:
                table = Table(min_height=180 if index == 0 else 96)
            heading = label("", "heading")
            detail = label("", "muted")
            detail.setWordWrap(True)
            box = QVBoxLayout(page)
            box.setContentsMargins(0, 0, 0, 6)
            if index == 1:
                self.wlan_select.setStyleSheet("padding: 3px 8px;")
            else:
                box.addWidget(heading)
            box.addWidget(detail)
            extra = None
            section = label("", "heading")
            if index == 1:
                box.addWidget(table)
                plot_controls = QHBoxLayout()
                plot_controls.addWidget(section, 1)
                plot_controls.addWidget(self.wlan_select)
                box.addLayout(plot_controls)
                box.addWidget(self.wlan_plot)
            elif index in (0, 4, 5):
                side = QVBoxLayout()
                side.addWidget(section)
                secondary = self.system_plot if index == 0 else Table()
                side.addWidget(secondary)
                side.addStretch()
                pair = QHBoxLayout()
                pair.addWidget(table, 1, ALIGN.AlignTop)
                pair.addLayout(side, 1)
                box.addLayout(pair)
                extra = secondary if index != 0 else None
            else:
                box.addWidget(table)
            box.addStretch()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
            self.parts.append((heading, detail, table, section, extra))
        outer.addWidget(self.pages, 1)
        self.footer = label("", "muted")
        self.footer.setWordWrap(True)
        footer = QHBoxLayout()
        footer_text = QVBoxLayout()
        footer_text.addWidget(self.footer)
        self.web_address = label("", "muted")
        self.web_address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.web_address.hide()
        footer_text.addWidget(self.web_address)
        footer.addLayout(footer_text, 1)
        self.flags = Flags()
        self.flags.selected.connect(self.language_requested)
        footer.addWidget(self.flags)
        self.exit_button = named(QPushButton(), "exit")
        self.exit_button.clicked.connect(lambda: self.quit_requested.emit())
        footer.addWidget(self.exit_button)
        outer.addLayout(footer)
        self.setCentralWidget(shell)

    def closeEvent(self, event):
        if self.allow_close:
            super().closeEvent(event)
            return
        event.ignore()
        self.quit_requested.emit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            self.window_state_changed.emit()

    def translate(self, key):
        return tr(self.language, key)

    def value(self, value):
        if value is None:
            return self.translate("unknown")
        return self.translate("on" if value else "off") if isinstance(value, bool) else str(value)

    def known_status(self, value):
        return status_text(self.language, value) if isinstance(value, str) else self.value(value)

    def retranslate(self):
        for key in ("select_device", "start", "stop", "settings", "screensaver", "web"):
            getattr(self, key + "_button").setText(self.translate(key))
        self.web_button.setToolTip(self.translate("web_tip"))
        self.minimize_button.setToolTip(self.translate("minimize"))
        self.minimize_button.setAccessibleName(self.translate("minimize"))
        self.exit_button.setText(self.translate("quit"))
        self.exit_button.setToolTip(self.translate("quit") + " (Ctrl+Q)")
        self.flags.retranslate(self.language)
        for key, (heading, _) in self.metrics.items():
            heading.setText(self.translate(key).upper())
        for index, module in enumerate(MODULES):
            title = f"M{index + 1}  {self.translate(module).upper()}"
            self.nav[index].setText(title)
            self.parts[index][0].setText(title)
        for plot in (self.system_plot, self.wlan_plot):
            plot.empty = self.translate("telemetry_history_empty")
            plot.update()
        self.switch(self.selected)
        self.refresh()

    def switch(self, index):
        self.selected = index
        for i, button in enumerate(self.nav):
            button.setChecked(i == index)
        self.pages.setCurrentIndex(index)
        self.render_page()

    def refresh(self):
        self.snapshot = self.engine.snapshot()
        sample = self.snapshot.get("sample") or {}
        stamp = self.snapshot.get("sample_at")
        if stamp != self.last_sample:
            self.last_sample = stamp
            if stamp is None:
                self.wlan_history.clear()
            adapters = (sample.get("wlan") or {}).get("adapters", [])
            next_history = {}
            for entry in adapters:
                series = self.wlan_history.get(entry["name"], deque(maxlen=60))
                series.append((entry.get("rx_bps"), entry.get("tx_bps")))
                next_history[entry["name"]] = series
            self.wlan_history = next_history
        system = sample.get("system") or {}
        link = self.snapshot.get("dongle") or {}
        transport = self.snapshot.get("transport") or {}
        mode = self.snapshot.get("engine_state")
        online = self.snapshot.get("usb_state")
        self.link.setText(f"{self.translate('usb_state').upper()}  ·  {self.known_status(online).upper()}")
        self.link.setStyleSheet("color: " + ("#b6ff00" if online == "connected" else "#ff84d4" if online in ("lost", "error") else "#00e5ff"))
        self.link_port.setText(f"{self.value(link.get('tty'))}  ·  {self.value(speed(link.get('speed_kbps')))}")
        approval = self.snapshot["device_approval"]
        self.device_approval.setText(self.translate(approval))
        self.select_device_button.setEnabled(approval != "device_approved" and not self.stopping)
        self.start_button.setEnabled(mode in {"stopped", "error"} and not self.stopping)
        self.stop_button.setEnabled(mode in {"starting", "running"} and not self.stopping)
        state = self.snapshot.get("animation", "idle")
        self.logo.activity = state
        aggregate = {
            "cpu": self.unit(system.get("cpu_pct"), " %"), "ram": self.unit(system.get("ram_pct"), " %"),
            "temperature": self.unit(system.get("cpu_temperature_c"), " °C"),
            "telemetry": self.known_status(transport.get("freshness")).upper(),
            "alerts": str(len(self.snapshot.get("alerts", []))),
        }
        for key, value in aggregate.items():
            self.metrics[key][1].setText(value)
        telemetry_color = {"STALE": "#ffc16b", "OFFLINE": "#ff84d4", "UNKNOWN": "#a4bbc8"}
        for key, color in (("telemetry", telemetry_color.get(transport.get("freshness"), "#b6ff00")),
                           ("alerts", "#ff84d4" if self.snapshot.get("alerts") else "#b6ff00")):
            number = self.metrics[key][1]
            style = f"color: {color}"
            if number.styleSheet() != style:
                number.setStyleSheet(style)
        self.footer.setText(f"{self.translate('host')} {self.known_status(self.snapshot.get('host_status'))}    "
                            f"{self.translate('frames')} {transport.get('frames_written', 0)}    "
                            f"{self.translate('ack')} {self.value(transport.get('dongle_processing_confirmed'))}")
        self.render_page()

    def unit(self, value, suffix):
        return self.value(f"{value:g}{suffix}" if finite(value) else None)

    def render_page(self):
        if not self.parts:
            return
        routes = (self.snapshot.get("sample") or {})
        render = (self.render_system, self.render_wlan, self.render_sdr, self.render_usb, self.render_bt, self.render_alerts)
        render[self.selected](routes)

    def render_system(self, data):
        _, note, table, heading, _ = self.parts[0]
        system = data.get("system", {})
        disk = system.get("disk") or {}
        total = disk.get("total_bytes")
        used = disk.get("used_bytes")
        storage = f"{used / 2**30:.1f} / {total / 2**30:.1f} GiB  ·  {self.unit(disk.get('used_pct'), ' %')}" if finite(total) and finite(used) else self.value(None)
        note.setText(f"{self.translate('host')} {self.value(system.get('host'))}  ·  {self.value(local_time(self.snapshot.get('sample_at')))}")
        rows = [("cpu", self.unit(system.get("cpu_pct"), " %")), ("ram", self.unit(system.get("ram_pct"), " %")),
                ("temperature", self.unit(system.get("cpu_temperature_c"), " °C")),
                ("uptime", self.value(duration(system.get("uptime_s"), self.translate("days_short")))),
                ("disk", storage)]
        table.populate([self.translate("system"), self.translate("status")], [(self.translate(k), v) for k, v in rows])
        heading.setText(self.translate("sys_chart"))
        self.system_plot.set_samples([(row["cpu_pct"], row["ram_pct"]) for row in self.engine.history(limit=60)])

    def render_wlan(self, data):
        _, note, table, heading, _ = self.parts[1]
        wlan = data.get("wlan", {})
        adapters = wlan.get("adapters", [])
        def pref(family):
            value = (wlan.get("preferred") or {}).get(family) or {}
            return self.value(value.get("interface"))
        note.setText(f"{self.translate('preferred4')} {pref('ipv4')}  ·  {self.translate('preferred6')} {pref('ipv6')}" if adapters else self.translate("no_wireless"))
        def route(row, family):
            status = (row.get("routing") or {}).get(family) or {}
            return f"{self.known_status(status.get('role'))} / {self.value(status.get('metric'))}"
        rows = [(row["name"], self.known_status(row.get("attachment")), self.value(row.get("model")), self.value(row.get("driver")),
                 self.known_status(row.get("mode")), self.value(row.get("channel")), self.unit(row.get("frequency_mhz"), " MHz"),
                 route(row,"ipv4"), route(row,"ipv6"), self.known_status(row.get("comparison")) +
                 (" · " + ", ".join(f"{d['field']}: {d['expected']} → {d['observed']}" for d in row["differences"]) if row.get("differences") else ""))
                for row in adapters]
        table.populate([self.translate(key) for key in ("adapter", "status", "model", "driver", "mode", "channel",
                       "frequency", "route4", "route6", "compare")], rows)
        names = [entry["name"] for entry in adapters]
        if names != [self.wlan_select.itemText(index) for index in range(self.wlan_select.count())]:
            keep = self.wlan_select.currentText() or wlan.get("firmware_adapter")
            self.wlan_select.clear()
            self.wlan_select.addItems(names)
            if keep in names:
                self.wlan_select.setCurrentText(keep)
        self.wlan_select.setEnabled(bool(names))
        heading.setText(self.translate("traffic_chart"))
        self.render_wlan_plot()

    def render_wlan_plot(self, index=None):
        self.wlan_plot.set_samples(list(self.wlan_history.get(self.wlan_select.currentText(), ())))

    def render_sdr(self, data):
        _, note, table, _, _ = self.parts[2]
        sdr = data.get("sdr", {})
        note.setText("  ·  ".join(f"{self.translate(key)}: {self.known_status(sdr.get(key))}" for key in ("status", "stream", "rx", "tx")))
        devices = sdr.get("devices")
        rows = [(self.value(row.get("port")), self.value(row.get("id")), self.value(row.get("model")), self.known_status(row.get("status")))
                for row in devices or []]
        empty = self.value(None) if devices is None else self.translate("no_devices")
        table.populate([self.translate(k) for k in ("port", "usb_id", "model", "status")], rows or [(empty, "", "", "")])

    def render_usb(self, data):
        _, note, table, _, _ = self.parts[3]
        devices = data.get("usb")
        note.setText(f"{self.translate('usb_state')} · {self.known_status(self.snapshot.get('usb_state'))}")
        rows = [(self.value(row.get("port")), self.value(row.get("id")), self.value(row.get("name")),
                 self.value(", ".join(row.get("drivers") or []) or None), self.value(speed(row.get("speed_kbps"))),
                 self.value(row.get("hub")), self.known_status(row.get("status"))) for row in devices or []]
        table.populate([self.translate(k) for k in ("port", "usb_id", "device", "driver", "speed", "hub", "status")], rows or
                       [((self.value(None) if devices is None else self.translate("no_devices")), "", "", "", "", "", "")])

    def render_bt(self, data):
        _, note, table, heading, extra = self.parts[4]
        bt = data.get("bt", {})
        note.setText(f"{self.translate('activity')} · {self.value(bt.get('active'))}")
        rows = [(self.value(row.get("name")), self.value(row.get("usb_id")), self.value(row.get("powered")),
                 self.value(row.get("connected")), self.value(row.get("active"))) for row in bt.get("adapters") or []]
        for row in bt.get("nordic") or []:
            rows.append((self.value(row.get("name")), self.value(row.get("id")), self.value(row.get("mode")), self.value(None), self.value(None)))
        table.populate([self.translate(k) for k in ("adapter", "usb_id", "power", "connected", "activity")], rows or
                       [(self.translate("no_devices"), "", "", "", "")])
        heading.setText(self.translate("connections"))
        connections = bt.get("connections")
        extra.populate([self.translate("adapter"), self.translate("device")],
                       [(self.value(row.get("adapter")), self.value(row.get("name"))) for row in connections or []] or
                       [(self.value(None) if connections is None else self.translate("no_connections"), "")])

    def alert_text(self, row):
        code = row.get("code", "")
        key = ("usb_lost" if code == "dongle_lost" else "serial_error" if code.startswith(("usb_interrupted", "telemetry_send"))
               else "mismatch" if code.startswith("wlan.mismatch") else "stale_error" if code.endswith("stale")
               else code if code in {"sender_busy", "engine_failure"} else "source_error")
        return self.translate(key)

    def render_alerts(self, data):
        _, note, table, heading, extra = self.parts[5]
        note.setText(self.translate("active_alerts"))
        alerts = self.snapshot.get("alerts", [])
        table.populate([self.translate(k) for k in ("status", "code", "alerts")],
                       [(self.known_status(row.get("priority")), row.get("code", ""), self.alert_text(row)) for row in alerts] or
                       [(self.translate("no_alerts"), "", "")])
        heading.setText(self.translate("events"))
        event_names = {"transport": "transport_event", "alert_raised": "raised", "alert_cleared": "cleared"}
        def describe(row):
            kind = row.get("kind", "")
            return (status_text(self.language, event_names.get(kind, kind)),
                    self.known_status(row.get("state")) if kind == "transport" else
                    (row.get("alert") or {}).get("code") or row.get("code") or row.get("port") or row.get("tty") or "")
        extra.populate([self.translate(k) for k in ("time", "events", "code")],
                       [(self.value(local_time(row.get("at"))), *describe(row))
                        for row in reversed(self.snapshot.get("events", []))] or
                       [(self.translate("no_events"), "", "")])
