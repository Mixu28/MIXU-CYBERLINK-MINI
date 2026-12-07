"""Qt compositor for the original CYBER-INTRO-GOLD layers."""

from collections import deque
from functools import lru_cache
import importlib.util
import math
import time
from pathlib import Path

from PyQt6.QtCore import QDateTime, QLocale, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter,
                         QPen, QPixmap, QTransform)
from PyQt6.QtWidgets import QDialog, QWidget

from .locale import REGIONS

RESOURCE = Path(__file__).resolve().parents[1] / "resources" / "CYBER-INTRO-GOLD"
REFERENCE = RESOURCE / "reference"
ICON = REFERENCE / "assets/icons/mixu-cyberlink-512.png"
WIDTH, HEIGHT = 960, 540
LIME, CYAN, MAGENTA = QColor("#b6ff00"), QColor("#00d9ff"), QColor("#ff00b4")
INK, WHITE = QColor("#050e11"), QColor("#e2f4f4")
FONT = "DejaVu Sans Mono"
ALIGN = Qt.AlignmentFlag
SMOOTH = QPainter.RenderHint.SmoothPixmapTransform
AA = QPainter.RenderHint.Antialiasing


def register_fonts():
    for name in ("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf", "DejaVuSans-Bold.ttf"):
        if QFontDatabase.addApplicationFont(str(RESOURCE / "fonts/dejavu" / name)) < 0:
            raise RuntimeError(f"Original font could not be loaded: {name}")


def font(size, bold=False):
    value = QFont(FONT)
    value.setPixelSize(size)
    value.setBold(bold)
    return value


def image_from_pillow(value):
    rgba = value.convert("RGBA")
    return QImage(rgba.tobytes(), rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888).copy()


def viewport(bounds, width, height):
    width_ratio = bounds.width() / width
    scale = min(width_ratio, bounds.height() / height)
    return QRectF(bounds.center().x() - width * scale / 2,
                  bounds.center().y() - height * scale / 2, width * scale, height * scale)


def text(painter, rect, value, size, color=WHITE, bold=False, align=ALIGN.AlignCenter):
    painter.setFont(font(size, bold))
    painter.setPen(color)
    painter.drawText(rect, int(align), value)


class Rotation:
    """Perspective turn and neon extrusion around the original alpha silhouette."""

    def __init__(self, source):
        if source.isNull():
            raise RuntimeError("The original MIXU M could not be loaded")
        self.front = source
        self.back = source.transformed(QTransform.fromScale(-1, 1))
        side = QPixmap(source.size())
        side.fill(Qt.GlobalColor.transparent)
        p = QPainter(side)
        gradient = QLinearGradient(0, 0, 0, side.height())
        for index, color in enumerate(("#00ebff", "#ff00b4", "#1a573f", "#afff00", "#00dcff", "#ff00b4")):
            gradient.setColorAt(index / 5, QColor(color))
        p.fillRect(side.rect(), gradient)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.drawPixmap(0, 0, source)
        p.end()
        self.side = side
        self.side_back = side.transformed(QTransform.fromScale(-1, 1))

    @lru_cache(maxsize=108)
    def pose(self, index):
        angle = math.tau * index / 48
        cosine = math.cos(angle)
        face, edge = (self.front, self.side) if cosine >= 0 else (self.back, self.side_back)
        width, height = face.width(), face.height()
        face_width = max(2, round(width * abs(cosine)))
        depth = round(math.sin(angle) * width * 0.10)
        result = QPixmap(width + 2 * round(width * .10), height)
        result.fill(Qt.GlobalColor.transparent)
        p = QPainter(result)
        p.setRenderHint(SMOOTH)
        x = (result.width() - face_width) / 2
        direction = 1 if depth >= 0 else -1
        for offset in range(abs(depth), 0, -2):
            p.drawPixmap(QRectF(x + direction * offset, 0, face_width, height), edge, QRectF(edge.rect()))
        p.drawPixmap(QRectF(x, 0, face_width, height), face, QRectF(face.rect()))
        p.end()
        return result

    def draw(self, painter, rect, elapsed, period):
        pose = self.pose(round(elapsed * 48 / period) % 48)
        margin = rect.width() * (pose.width() - self.front.width()) / self.front.width() / 2
        painter.drawPixmap(rect.adjusted(-margin, 0, margin, 0), pose, QRectF(pose.rect()))


class Scene:
    def __init__(self):
        target = REFERENCE / "gui/cyber_intro.py"
        spec = importlib.util.spec_from_file_location("mini04_gold_intro", target)
        original = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(original)
        original_scene = original.CyberIntro(REFERENCE / "assets/splash/cyber_intro.png", (WIDTH, HEIGHT))
        original_scene.init_matrix()
        self.base = QPixmap.fromImage(image_from_pillow(original_scene.background))
        self.rain_mask = self._mask(original_scene.matrix_mask, (0, 0, 0))
        self.eye = self._mask(original_scene.eye_mask, (160, 255, 0))
        self.logo = Rotation(QPixmap.fromImage(image_from_pillow(original_scene.logo)))
        x0, y0, x1, y1 = original_scene.bounds
        self.logo_rect = QRectF(x0, y0, x1 - x0, y1 - y0)
        self.icon = Rotation(QPixmap(str(ICON)).scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation))
        self.streams = original_scene.matrix_streams
        self.line_height = max(10, round(16 * original_scene.sy))
        self.rain = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
        self.frame = QPixmap(WIDTH, HEIGHT)
        self.glyphs = self._build_glyphs()
        self.clock_key = None
        self.clock_panel = None

    @staticmethod
    def _mask(alpha, rgb):
        from PIL import Image

        value = Image.new("RGBA", alpha.size, (*rgb, 255))
        value.putalpha(alpha)
        return image_from_pillow(value).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

    def _build_glyphs(self):
        atlas = {}
        colors = {stream[3] for stream in self.streams}
        for color in colors:
            for level in range(1, 7):
                hue = QColor(*[round(component * level / 6) for component in color])
                for character in "0123456789ABCDEF":
                    tile = QPixmap(12, 16)
                    tile.fill(Qt.GlobalColor.transparent)
                    p = QPainter(tile)
                    p.setFont(font(10))
                    halo = QColor(hue)
                    halo.setAlpha(65)
                    p.setPen(halo)
                    p.drawText(2, 12, character)
                    p.setPen(hue)
                    p.drawText(1, 11, character)
                    p.end()
                    atlas[color, level, character] = tile
        return atlas

    def _matrix(self, elapsed):
        self.rain.fill(Qt.GlobalColor.transparent)
        p = QPainter(self.rain)
        span = HEIGHT + self.line_height * 26
        phase = int(elapsed * 5)
        for x, start, speed, color, chars, depth in self.streams:
            y = int((start + elapsed * speed) % span)
            for index in range(depth):
                yy = y - index * self.line_height
                if 0 <= yy < HEIGHT:
                    fade = max(1, round(6 * (1 - index / depth) ** 1.6))
                    p.drawPixmap(x, yy - 10, self.glyphs[color, fade, chars[(index + phase) % 32]])
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        p.drawImage(0, 0, self.rain_mask)
        p.end()

    @staticmethod
    def branding(p):
        # This overlay covers the baked product copy without editing the source PNG.
        area = QRectF(518, 226, 376, 131)
        fade = QLinearGradient(area.left(), 0, area.right(), 0)
        for position, alpha in ((0, 0), (.07, 255), (.94, 255), (1, 0)):
            fade.setColorAt(position, QColor(2, 14, 14, alpha))
        p.fillRect(area, fade)
        text(p, QRectF(534, 239, 337, 39), "MIXU CYBERLINK", 29, LIME, True)
        text(p, QRectF(534, 279, 337, 29), "M I N I", 24, CYAN, True)
        p.setPen(QPen(MAGENTA, 1))
        p.drawLine(QPointF(596, 317), QPointF(809, 317))
        text(p, QRectF(534, 321, 337, 22), "V1.0 PROFESSIONAL", 14)

    def compose(self, elapsed, language, status, progress):
        self._matrix(elapsed)
        p = QPainter(self.frame)
        p.setRenderHints(SMOOTH | AA)
        p.drawPixmap(0, 0, self.base)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.drawImage(0, 0, self.rain)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setOpacity(.28 + .62 * (1 + math.sin(math.tau * elapsed / 1.6)) / 2)
        p.drawImage(0, 0, self.eye)
        p.setOpacity(1)
        self.logo.draw(p, self.logo_rect, elapsed, 2.5)
        self.branding(p)
        if progress is None:
            self.draw_clock(p, language, status)
        else:
            self.draw_progress(p, elapsed, progress, status)
        p.end()
        return self.frame

    @staticmethod
    def draw_progress(p, elapsed, progress, status):
        p.fillRect(QRectF(540, 381, 324, 58), QColor("#041511"))
        p.setPen(QPen(CYAN, 1))
        p.drawRoundedRect(QRectF(540, 381, 324, 58), 7, 7)
        p.setPen(QPen(CYAN, 2))
        p.drawArc(QRectF(551, 397, 20, 20), round(elapsed * 240 * 16), 110 * 16)
        text(p, QRectF(578, 386, 221, 22), status, 12, WHITE, align=ALIGN.AlignLeft | ALIGN.AlignVCenter)
        text(p, QRectF(802, 386, 54, 22), f"{progress}%", 13, LIME, True)
        bar = QRectF(578, 414, 264, 10)
        p.setPen(QPen(QColor("#32634a"), 1))
        p.setBrush(INK)
        p.drawRoundedRect(bar, 5, 5)
        if progress:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(LIME)
            p.drawRoundedRect(QRectF(578, 414, bar.width() * progress / 100, 10), 5, 5)

    def draw_clock(self, p, language, status):
        now = QDateTime.currentDateTime()
        key = (now.toSecsSinceEpoch(), language, status)
        if key != self.clock_key:
            self.clock_key = key
            locale = QLocale(REGIONS[language])
            panel = QPixmap(334, 99)
            panel.fill(QColor("#02120f"))
            draw = QPainter(panel)
            draw.setRenderHint(AA)
            draw.setPen(QPen(CYAN, 1))
            draw.drawRoundedRect(QRectF(1, 1, 332, 96), 10, 10)
            text(draw, QRectF(3, 5, 328, 51), now.toString("HH:mm:ss"), 45, LIME, True)
            text(draw, QRectF(3, 57, 328, 18), locale.toString(now.date(), "dddd · dd.MM.yyyy"), 13, CYAN)
            text(draw, QRectF(3, 78, 328, 13), status, 11, MAGENTA)
            draw.end()
            self.clock_panel = panel
        p.drawPixmap(534, 370, self.clock_panel)


class SceneWindow(QDialog):
    finished_intro = pyqtSignal()

    def __init__(self, scene, *, language, saver=False, status=None, parent=None):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.scene, self.language, self.saver = scene, language, saver
        self.status = status or (lambda: "")
        self.progress = 0
        self.started = None
        self.paint_times = deque(maxlen=1500)
        self.timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer, interval=33)
        self.timer.timeout.connect(self.animate)

    def showEvent(self, event):
        super().showEvent(event)
        self.started = time.monotonic()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def elapsed(self):
        return 0 if self.started is None else time.monotonic() - self.started

    def animate(self):
        if not self.saver and self.elapsed() >= 10:
            self.hide()
            self.finished_intro.emit()
        else:
            self.update()

    def paintEvent(self, event):
        frame = self.scene.compose(self.elapsed(), self.language, self.status(), None if self.saver else self.progress)
        p = QPainter(self)
        p.setRenderHint(SMOOTH)
        bounds = QRectF(self.rect())
        p.fillRect(bounds, Qt.GlobalColor.black)
        p.drawPixmap(viewport(bounds, WIDTH, HEIGHT), frame, QRectF(frame.rect()))
        p.end()
        self.paint_times.append(time.monotonic())

    def keyPressEvent(self, event):
        if self.saver and event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        if self.saver and event.button() == Qt.MouseButton.LeftButton:
            self.close()


class Logo(QWidget):
    def __init__(self, rotation):
        super().__init__()
        self.rotation, self.activity = rotation, "idle"
        self.setFixedSize(104, 79)
        self.speed, self.angle_time, self.enabled, self.active = 1.0, 0.0, True, True
        self.last = time.monotonic()
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.advance)

    def showEvent(self, event):
        super().showEvent(event)
        self.sync()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def sync(self):
        if self.enabled and self.active and self.isVisible():
            if not self.timer.isActive():
                self.last = time.monotonic()
                self.timer.start()
        else:
            self.timer.stop()
            self.update()

    def advance(self):
        now = time.monotonic()
        rate = 1.5 if self.activity in {"rx", "tx", "rx_tx"} else .45 if self.activity in {"waiting", "stale", "error"} else 1
        self.angle_time += min(now - self.last, .15) * self.speed * rate
        self.last = now
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(SMOOTH)
        self.rotation.draw(p, viewport(QRectF(self.rect()), 1, 1), self.angle_time if self.enabled else 0, 4)
