"""Qt flag controls matching the GOLD language selector."""

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QToolButton, QWidget

from .locale import SUPPORTED, tr


def flag_image(code):
    # Pixel geometry and palette from CYBER-INTRO-GOLD/reference/gui/language_switch.py.
    width, height = 32, 20
    image = QImage(width, height, QImage.Format.Format_RGB32)
    for y in range(height):
        for x in range(width):
            if code == "de":
                color = "#000000" if y < 7 else "#DD0000" if y < 14 else "#FFCE00"
            elif code == "pl":
                color = "#FFFFFF" if y < 10 else "#DC143C"
            else:
                color = "#012169"
                d1, d2 = y - x * height / width, y + x * height / width - height
                if min(abs(d1), abs(d2)) < 2.8:
                    color = "#FFFFFF"
                if min(abs(d1 - .8), abs(d2 + .8)) < 1:
                    color = "#C8102E"
                if abs(x - 15.5) < 4.5 or abs(y - 9.5) < 3.5:
                    color = "#FFFFFF"
                if abs(x - 15.5) < 2.5 or abs(y - 9.5) < 1.5:
                    color = "#C8102E"
            image.setPixelColor(x, y, QColor(color))
    return image


class Flags(QWidget):
    selected = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        group = QButtonGroup(self)
        self.buttons = {}
        self.setStyleSheet("""
            QToolButton { font-size: 10px; font-weight: bold; color: #a4bbc8; padding: 2px 3px;
                          background: #101e2b; border: 1px solid #64748b; }
            QToolButton:checked { color: #00ff99; border-color: #00ff99; }
            QToolButton:hover, QToolButton:focus { border-color: #00e5ff; }
        """)
        for code in SUPPORTED:
            button = QToolButton()
            button.setText(code.upper())
            button.setIcon(QIcon(QPixmap.fromImage(flag_image(code))))
            button.setIconSize(QSize(32, 20))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setCheckable(True)
            button.clicked.connect(lambda checked, value=code: self.selected.emit(value))
            group.addButton(button)
            row.addWidget(button)
            self.buttons[code] = button

    def retranslate(self, language):
        self.setAccessibleName(tr(language, "language_help"))
        for code, button in self.buttons.items():
            button.setChecked(code == language)
            button.setToolTip(tr(language, code))
            button.setAccessibleName(tr(language, code))
