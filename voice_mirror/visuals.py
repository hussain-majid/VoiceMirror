"""Native controls, reusable drawing primitives and background portrait cache."""

import json
import math
import time
from functools import lru_cache

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QThreadPool,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from characters import BY_ID

from .bootstrap import BUNDLE_DIR
from .config import ASSETS_DIR

ART = BUNDLE_DIR / "assets"
BG, PANEL, FIELD, LINE = "#101119", "#1A1B27", "#242534", "#36374A"
INK, MUTED, ACCENT, LIVE, WARN, ERROR = (
    "#F5F4FC",
    "#B4B4CA",
    "#BAA5FF",
    "#69E4BD",
    "#FFD393",
    "#FF939F",
)
CENTER = Qt.AlignmentFlag.AlignCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
SMOOTH = Qt.TransformationMode.SmoothTransformation


def theme(app):
    app.setStyle("Fusion")
    font_id = QFontDatabase.addApplicationFont(str(ART / "fonts/DM-Sans.ttf"))
    families = QFontDatabase.applicationFontFamilies(font_id)
    font = QFont(families[0]) if families else app.font()
    font.setPixelSize(14)
    app.setFont(font)
    palette = app.palette()
    for role, color in (
        ("Window", BG),
        ("WindowText", INK),
        ("Base", FIELD),
        ("Button", FIELD),
        ("Text", INK),
        ("ButtonText", INK),
        ("PlaceholderText", MUTED),
        ("Highlight", ACCENT),
        ("HighlightedText", BG),
        ("ToolTipBase", FIELD),
        ("ToolTipText", INK),
    ):
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QFrame#panel {{background:{PANEL}; border-radius:16px;}}
        QFrame#dock {{background:{PANEL}; border-top:1px solid {LINE};}}
        QLineEdit, QComboBox, QPlainTextEdit {{
            background:{FIELD}; border:1px solid {LINE}; padding:0 12px; border-radius:8px;
            min-height:36px; selection-background-color:{ACCENT}; selection-color:{BG};
        }}
        QPlainTextEdit {{padding:10px; color:{MUTED};}}
        QComboBox::drop-down {{border:0; width:24px;}}
        QComboBox::down-arrow {{image:url("{(ART / "icons/chevron-down.svg").as_posix()}"); width:16px; height:16px;}}
        QComboBox QAbstractItemView {{background:{FIELD}; padding:4px; outline:none;}}
        QComboBox::item {{min-height:30px;}}
        QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{border:1px solid {ACCENT};}}
        QSlider {{height:22px;}}
        QSlider::groove:horizontal {{height:5px; border-radius:2px; background:{LINE};}}
        QSlider::sub-page:horizontal {{background:{ACCENT}; border-radius:2px;}}
        QSlider::handle:horizontal {{background:{INK}; width:14px; margin:-5px 0; border-radius:7px;}}
        QSlider::handle:horizontal:focus {{border:2px solid {ACCENT};}}
        QSlider::handle:horizontal:disabled, QSlider::sub-page:horizontal:disabled {{background:#58586C;}}
        QScrollArea {{background:transparent; border:none;}}
        QScrollBar:vertical {{background:transparent; width:8px;}}
        QScrollBar::handle:vertical {{background:#49495F; border-radius:4px; min-height:32px;}}
        QScrollBar::handle:vertical:disabled {{background:transparent;}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:none;}}
        QCheckBox {{spacing:10px; padding:5px;}}
        QCheckBox::indicator {{width:16px; height:16px; border-radius:4px; border:1px solid {MUTED};}}
        QCheckBox::indicator:checked {{background:{ACCENT}; image:url("{(ART / "icons/check.svg").as_posix()}");}}
        QCheckBox:focus {{color:{ACCENT};}}
        QToolTip {{color:{INK}; background:{FIELD}; padding:6px; border:1px solid {LINE};}}
    """)


def layout(parent=None, horizontal=False, gap=12, padding=0):
    box = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    box.setContentsMargins(*((padding,) * 4 if isinstance(padding, int) else padding))
    box.setSpacing(gap)
    return box


def panel(name="panel"):
    frame = QFrame()
    frame.setObjectName(name)
    return frame


def font(size, weight=500):
    face = QFont(QApplication.font())
    face.setPixelSize(size)
    face.setWeight(QFont.Weight(weight))
    return face


def label(text, size=14, color=INK, weight=500):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setFont(font(size, weight))
    widget.setStyleSheet(f"color:{color}; background:transparent")
    return widget


@lru_cache(maxsize=128)
def icon(name, color=INK, size=18):
    source = (ART / "icons" / f"{name}.svg").read_bytes().replace(b"currentColor", color.encode())
    renderer = QSvgRenderer(source)
    bitmap = QPixmap(size * 3, size * 3)
    bitmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(bitmap)
    renderer.render(painter)
    painter.end()
    bitmap.setDevicePixelRatio(3)
    return QIcon(bitmap)


def animate(owner, setter):
    motion = QVariantAnimation(owner)
    motion.setDuration(180)
    motion.setEasingCurve(QEasingCurve.Type.OutCubic)
    motion.valueChanged.connect(setter)
    return motion


def transition(motion, start, end):
    motion.stop()
    motion.setStartValue(start)
    motion.setEndValue(end)
    motion.start()
    if QApplication.instance().property("reduceMotion"):
        motion.setCurrentTime(motion.duration())


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(u + (v - u) * t for u, v in zip(a.getRgbF(), b.getRgbF())))


def keyboard_focus(widget):
    return widget.hasFocus() and widget.window().testAttribute(
        Qt.WidgetAttribute.WA_KeyboardFocusChange
    )


class Button(QPushButton):
    def __init__(self, text, glyph, action, kind="normal", tip=""):
        super().__init__(text)
        self.glyph = glyph
        self.kind = kind
        self.live = 0.
        self.live_motion = animate(self, self._live)
        self.clicked.connect(action)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(14, 600))
        self.setFixedHeight(38)
        self.setToolTip(tip)
        self.setAccessibleName(text or tip)
        self.hover = 0.0
        self.motion = animate(self, self._hover)

    def _hover(self, value):
        self.hover = value
        self.update()

    def enterEvent(self, event):
        transition(self.motion, self.hover, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        transition(self.motion, self.hover, 0.0)
        super().leaveEvent(event)

    def sizeHint(self):
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(width + (26 if self.glyph else 0) + 28 if width else 38, 38)

    def _live(self, value):
        self.live = value
        self.update()

    def state(self, text, glyph, kind):
        if self.kind != kind and "stop" in (self.kind, kind):
            transition(self.live_motion, self.live, float(kind == "stop"))
        self.setText(text)
        self.setAccessibleName(text or self.toolTip())
        self.glyph, self.kind = glyph, kind
        self.updateGeometry()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg, ink = {
            "primary": (ACCENT, BG),
            "stop": (ERROR, BG),
            "quiet": ("transparent", MUTED),
            "selected": ("#302843", ACCENT),
            "normal": (FIELD, INK),
        }[self.kind]
        if self.kind in ("primary", "stop"):
            bg = mix(ACCENT, ERROR, self.live)
        if not self.isEnabled():
            bg, ink = FIELD, "#9595AC"
        elif self.isDown():
            bg = mix(bg, BG, 0.24)
        elif self.hover:
            bg = mix(
                bg,
                INK if self.kind != "quiet" else FIELD,
                self.hover * (1 if self.kind == "quiet" else 0.13),
            )
        p.setBrush(QColor(bg))
        p.setPen(QPen(QColor(INK), 2) if keyboard_focus(self) else Qt.PenStyle.NoPen)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        p.setPen(QColor(ink))
        x = (self.width() - self.sizeHint().width() + 28) // 2
        if self.glyph:
            if not self.text():
                x = (self.width() - 18) // 2
            icon(self.glyph, ink).paint(p, x, (self.height() - 18) // 2, 18, 18)
            x += 26
        p.drawText(self.rect().adjusted(x, 0, 0, 0), LEFT, self.text())


class Portraits(QObject):
    loaded = Signal(str, float, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.cache = {}
        self.scale = 0
        try:
            self.metadata = json.loads((ART / "characters/manifest.json").read_text())
        except (OSError, ValueError):
            self.metadata = {}
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)

    def color(self, slug):
        return QColor(self.metadata.get(slug, {}).get("accent", ACCENT))

    def load(self, scale, first):
        if self.scale == scale:
            return
        self.scale = scale
        self.pool.clear()
        for slug in sorted(BY_ID, key=lambda key: key != first):
            self.pool.start(lambda s=slug: self._decode(s, scale))

    def _decode(self, slug, scale):
        for root in dict.fromkeys([ASSETS_DIR, ART]):
            for ext in ("png", "webp"):
                path = root / "characters" / f"{slug}.{ext}"
                if not path.is_file():
                    continue
                image = QImage(str(path))
                if image.isNull():
                    continue
                side = min(image.width(), image.height())
                image = image.copy(
                    (image.width() - side) // 2, (image.height() - side) // 2, side, side
                )
                sizes = {}
                for width in (208, 340):
                    scaled = image.scaledToWidth(round(width * scale), SMOOTH)
                    scaled.setDevicePixelRatio(scale)
                    sizes[width] = compose(scaled, width, self.color(slug), scale)
                self.loaded.emit(slug, scale, sizes)
                return


def compose(image, width, hue, scale):
    """Bake lighting and the label scrim once on the decoding worker."""
    stage = width == 340
    height = 268 if stage else 160
    surface = QImage(round(width * scale), round(height * scale), QImage.Format.Format_RGB32)
    surface.setDevicePixelRatio(scale)
    base = mix(PANEL, hue, 0.10)
    surface.fill(base)
    rect = QRectF(0, 0, width, height)
    glow = QRadialGradient(QPointF(width * 0.54, height * 0.46), width * 0.76)
    glow.setColorAt(0, mix(PANEL, hue, 0.78))
    glow.setColorAt(1, base)
    p = QPainter(surface)
    p.fillRect(rect, glow)
    p.drawImage(QPointF(0, -42 if stage else -23), image)
    if stage:
        shade = QLinearGradient(0, 0, 135, 0)
        shade.setColorAt(0, base)
        shade.setColorAt(1, QColor(0, 0, 0, 0))
    else:
        shade = QLinearGradient(0, 63, 0, 145)
        shade.setColorAt(0, QColor(14, 15, 23, 0))
        shade.setColorAt(1, QColor(14, 15, 23, 248))
    p.fillRect(rect, shade)
    p.end()
    return surface


def art(p, rect, slug, portraits, stage=False):
    width = 340 if stage else 208
    x = rect.width() - width if stage else (rect.width() - width) // 2
    image = portraits.cache.get(slug, {}).get(width)
    if stage or not image:
        p.fillRect(rect, mix(PANEL, portraits.color(slug), 0.10 if stage else 0.32))
    if image:
        p.drawImage(QPointF(x, -24 if stage and rect.height() < 210 else 0), image)
    else:
        p.setFont(font(56, 700))
        p.setPen(QColor(INK))
        p.drawText(QRectF(x, 0, width, rect.height()), CENTER, BY_ID[slug][1][:2].upper())


class Stage(QWidget):
    width_changed = Signal(int)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.width_changed.emit(event.size().width())

    def __init__(self, portraits):
        super().__init__()
        self.portraits = portraits
        self.slug = "clove"
        self.previous = None
        self.fade = animate(self, self._fade)
        self.alpha = 1.0
        self.setFixedHeight(244)

    def _fade(self, alpha):
        self.alpha = alpha
        self.update()

    def select(self, slug):
        if self.slug != slug:
            self.previous, self.slug = self.slug, slug
            transition(self.fade, 0.0, 1.0)
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 16, 16)
        p.setClipPath(clip)
        if self.previous and self.alpha < 1:
            art(p, self.rect(), self.previous, self.portraits, True)
            p.setOpacity(self.alpha)
        art(p, self.rect(), self.slug, self.portraits, True)


class Tile(QAbstractButton):
    def __init__(self, slug, portraits, select):
        super().__init__()
        self.slug, self.portraits = slug, portraits
        self.setText(BY_ID[slug][1])
        self.clicked.connect(lambda: select(slug))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(160)
        self.setMinimumWidth(138)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.selected = False
        self.badge = "Download"
        self._surface_key = None
        self.hover = 0.0
        self.motion = animate(self, self._hover)

    def _hover(self, value):
        self.hover = value
        self.update()

    def enterEvent(self, event):
        transition(self.motion, self.hover, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        transition(self.motion, self.hover, 0.0)
        super().leaveEvent(event)

    def status(self, selected, badge):
        if (self.selected, self.badge) != (selected, badge):
            self.selected, self.badge = selected, badge
            self.setAccessibleDescription(badge + (", selected" if selected else ""))
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        # Reuse the composed caption and rounded artwork while the roster
        # moves. Keep at most one resting surface per voice.
        scale = self.devicePixelRatioF()
        image = self.portraits.cache.get(self.slug, {}).get(208)
        key = (
            self.size(),
            scale,
            self.badge,
            self.selected,
            keyboard_focus(self),
            image.cacheKey() if image else None,
        )
        if self._surface_key != key:
            self._surface = QPixmap(self.size() * scale)
            self._surface.setDevicePixelRatio(scale)
            self._surface.fill(QColor(BG))
            with QPainter(self._surface) as buffer:
                self._draw(buffer)
            self._surface_key = key
        p.drawPixmap(0, 0, self._surface)
        if self.hover:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillPath(self._clip, QColor(255, 255, 255, int(self.hover * 18)))

    def _draw(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        p.setClipPath(clip)
        art(p, self.rect(), self.slug, self.portraits)
        self._clip = clip
        p.setFont(font(17, 700))
        p.setPen(QColor(INK))
        p.drawText(14, 126, self.text())
        p.setFont(font(12, 600))
        color = {"Active": ACCENT, "Ready": LIVE, "Loading": WARN}.get(self.badge, INK)
        if self.badge == "Download":
            icon("download", color, 13).paint(p, 14, 134, 13, 13)
        else:
            p.setBrush(QColor(color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(15, 137, 7, 7)
        p.setPen(QColor(color))
        p.drawText(32 if self.badge == "Download" else 28, 145, self.badge)
        if self.selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(self.width() - 34, 10, 24, 24)
            icon("check", BG, 16).paint(p, self.width() - 30, 14, 16, 16)
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        edge = INK if keyboard_focus(self) else ACCENT if self.selected else LINE
        p.setPen(QPen(QColor(edge), 2 if keyboard_focus(self) or self.selected else 1))
        p.drawPath(clip)


class Meter(QWidget):
    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.setFixedHeight(6)
        self.value = 0
        self.last = time.monotonic()

    def sample(self, rms):
        now = time.monotonic()
        target = max(0, min(1, 1 + math.log10(max(0.001, rms)) / 3))
        speed = 32 if target > self.value else 9
        new = self.value + (target - self.value) * (1 - math.exp(-speed * (now - self.last)))
        self.last = now
        if new < 0.003:
            new = 0
        if round(new * 48) != round(self.value * 48):
            self.update()
        self.value = new

    def paintEvent(self, event):
        p = QPainter(self)
        for i in range(48):
            x = i * self.width() // 48
            p.fillRect(
                x,
                0,
                (i + 1) * self.width() // 48 - x - 2,
                6,
                self.color if i < round(self.value * 48) else QColor(LINE),
            )
