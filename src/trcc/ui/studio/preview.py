"""The cooler's screen, always in view: the shared live preview in a white
frame with round corners, its name, and the two controls everyone uses."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ...core.commands import LcdSnapshot, SetBrightness, SetOrientation
from ...core.logs import per_frame
from ..presentation.lcd_panel import lcd_panel_for
from ..qt_background import dispatch_in_background
from ..qt_preview import FRAME_EDGE, PreviewSurface
from ..qt_words import say
from . import look as style

if TYPE_CHECKING:
    from ...core.ports import CommandBus
    from ...core.results import Result
    from ..bus_bridge import BusBridge
    from ..device_selection import DeviceSelection
    from .looks import Looks

log = logging.getLogger(__name__)
frame_log = per_frame(__name__)

#: The white rim round the screen.
RIM = 12
#: A drag of the slider is sent once it rests this long: each one renders and
#: sends a frame.
SETTLE_MS = 120
#: The dimmest the slider goes -- 0 is a black panel that looks broken.
DIMMEST = 5


def _no_bezel(asset: str) -> QPixmap:
    """studio paints its own frame (:class:`_Rim`), not the gui's pictures."""
    log.debug("_no_bezel: %s not used", asset)
    return QPixmap()


class _Rim(QWidget):
    """The frame, painted OVER the preview so the picture's square corners
    are covered.  Clicks go through it."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        log.debug("_Rim: built")
        self._screen = QRectF()
        self._round = False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(FRAME_EDGE, FRAME_EDGE)

    def fit(self, screen: QRectF, *, circle: bool) -> None:
        """Frame *screen* -- a circle for the round panel."""
        log.debug("_Rim.fit: %s circle=%s", screen, circle)
        self._screen, self._round = screen, circle
        self.update()

    def _shape(self, grow: float) -> QPainterPath:
        """The screen's outline, *grow* px larger all round."""
        frame_log.debug("_Rim._shape: grow=%s", grow)
        box = self._screen.adjusted(-grow, -grow, grow, grow)
        path = QPainterPath()
        if self._round:
            path.addEllipse(box)
        else:
            radius = min(32.0, min(self._screen.width(), self._screen.height()) / 6) + grow
            path.addRoundedRect(box, radius, radius)
        return path

    def paintEvent(self, event: QPaintEvent) -> None:
        """White everywhere but the screen, a soft shadow round the rim."""
        frame_log.debug("_Rim.paintEvent")
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        everything = QPainterPath()
        everything.addRect(QRectF(self.rect()))
        screen, rim = self._shape(0), self._shape(RIM)
        painter.fillPath(everything.subtracted(screen), QColor(style.WHITE))
        for step in range(10, 0, -1):
            painter.setPen(QPen(QColor(40, 60, 48, 5), step * 2))
            painter.drawPath(rim.translated(0, 3))
        painter.fillPath(rim.subtracted(screen), QColor(style.WHITE))
        painter.setPen(QPen(QColor(style.LINE), 1))
        painter.drawPath(rim)
        painter.end()


class StudioPreview(PreviewSurface):
    """The shared preview in studio's frame."""

    _rim: _Rim | None = None

    def __init__(self, app: CommandBus, bus: BusBridge, selection: DeviceSelection,
                 parent: QWidget | None = None) -> None:
        super().__init__(app, bus, selection, _no_bezel, parent)
        log.debug("StudioPreview: built")
        self.setFixedSize(FRAME_EDGE, FRAME_EDGE)

    def _apply_panel(self, resolution: tuple[int, int]) -> None:
        """The base insets the picture; the rim follows it."""
        super()._apply_panel(resolution)
        left, top, width, height, asset = lcd_panel_for(resolution).offset_info
        frame_log.debug("StudioPreview._apply_panel: %s", resolution)
        if self._rim is None:
            self._rim = _Rim(self._frame)
        self._rim.fit(QRectF(left, top, width, height), circle="round" in asset)
        self._rim.raise_()

    def _on_device_changed(self, key: str) -> None:
        """The last cooler went: its picture goes too (the base keeps it)."""
        super()._on_device_changed(key)
        log.debug("StudioPreview._on_device_changed: %r", key)
        if not key:
            self.set_placeholder("")

    def set_placeholder(self, text: str) -> None:
        """Why there is no picture -- in plain words when it is only that no
        cooler is there, the App's own when something is wrong."""
        log.debug("StudioPreview.set_placeholder: %s", text)
        if not self._selection.key:
            text = "Connect your cooler and it shows up here."
        elif text.startswith("Load a theme for"):      # the base names the USB id
            text = "Pick a theme to see it here."
        super().set_placeholder(text)
        self._label.setStyleSheet(f"background: {style.PALE}; color: {style.MUTED}; "
                                  "padding: 28px; font-size: 15px;")


class NowShowing(QWidget):
    """The preview, what it is, brightness and rotation."""

    def __init__(self, app: CommandBus, bus: BusBridge, selection: DeviceSelection,
                 looks: Looks, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        log.info("NowShowing: built")
        self._app = app
        self._selection = selection
        self._looks = looks
        self._orientation = 0
        style.ground(self, style.WHITE)
        self.setFixedWidth(FRAME_EDGE)

        heading = style.words(say(QLabel(self), "On your cooler now"), 14, style.MUTED, 500)
        self.preview = StudioPreview(app, bus, selection, self)
        self.title = style.words(QLabel(self), 21, weight=600)
        for label in (heading, self.title):
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        name = style.words(say(QLabel(self), "Brightness"), 15, weight=500)
        self._percent = style.words(QLabel(self), 15, style.MUTED)
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(DIMMEST, 100)
        self.slider.setPageStep(10)
        self.slider.setMinimumHeight(32)
        self.slider.setAccessibleName("Brightness")
        self.slider.setStyleSheet(style.SLIDER)
        turned = style.words(say(QLabel(self), "Rotation"), 15, weight=500)
        self._degrees = style.words(QLabel(self), 15, style.MUTED)
        self.rotate = say(QPushButton(self), "Rotate screen")
        self.rotate.setMinimumHeight(46)
        self.rotate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rotate.setStyleSheet(style.BUTTON)

        row = QHBoxLayout()
        row.addWidget(name)
        row.addStretch(1)
        row.addWidget(self._percent)
        # The angle in words: a square panel's picture is always drawn upright,
        # so a turn does not show in the preview.
        turn = QHBoxLayout()
        turn.addWidget(turned)
        turn.addStretch(1)
        turn.addWidget(self._degrees)
        controls = QVBoxLayout()
        controls.setContentsMargins(90, 14, 90, 0)
        controls.setSpacing(6)
        controls.addLayout(row)
        controls.addWidget(self.slider)
        controls.addSpacing(10)
        controls.addLayout(turn)
        controls.addSpacing(2)
        controls.addWidget(self.rotate)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 32, 0, 24)
        column.setSpacing(0)
        column.addWidget(heading)
        # The frame keeps room for the largest panel; a small one sits in the
        # middle of it, so the words are drawn up toward the screen.
        column.addSpacing(-36)
        column.addWidget(self.preview)
        column.addSpacing(-44)
        column.addWidget(self.title)
        column.addLayout(controls)
        column.addStretch(1)
        heading.raise_()
        self.title.raise_()

        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.setInterval(SETTLE_MS)
        self._settle.timeout.connect(self._send_brightness)
        self.slider.valueChanged.connect(self._on_slider)
        self.rotate.clicked.connect(self._on_rotate)
        selection.changed.connect(self.read)
        looks.shown.connect(self._on_shown)
        bus.settings_changed.connect(self._on_settings,
                                     type=Qt.ConnectionType.QueuedConnection)
        self.read()

    def read(self, *_event: object) -> None:
        """Brightness and rotation as the App holds them now."""
        key = self._selection.key
        for control in (self.slider, self.rotate):
            control.setEnabled(bool(key))
        if not key:
            log.debug("NowShowing.read: no device")
            self._percent.clear()
            self._degrees.clear()
            return
        snapshot = self._app.dispatch(LcdSnapshot(key=key))
        log.debug("NowShowing.read: %s brightness=%d orientation=%d", key,
                  snapshot.brightness, snapshot.orientation)
        self._orientation = snapshot.orientation
        self._degrees.setText(f"{snapshot.orientation}°")
        # Not under the user's hand: a drag of theirs is newer than this.
        if not self.slider.isSliderDown() and not self._settle.isActive():
            self.slider.blockSignals(True)
            self.slider.setValue(snapshot.brightness)
            self.slider.blockSignals(False)
            self._percent.setText(f"{snapshot.brightness}%")

    def _on_settings(self, event: object) -> None:
        """A device's setting changed, from any UI."""
        log.debug("NowShowing._on_settings: %s", type(event).__name__)
        if getattr(event, "key", None) == self._selection.key:
            self.read()

    def _on_shown(self) -> None:
        log.debug("NowShowing._on_shown: %s", self._looks.title)
        self.title.setText(self._looks.title)

    def _on_slider(self, value: int) -> None:
        """Say the number at once; send it when the hand rests."""
        log.debug("NowShowing._on_slider: %d", value)
        self._percent.setText(f"{value}%")
        self._settle.start()

    def _send_brightness(self) -> None:
        key, percent = self._selection.key, self.slider.value()
        log.debug("NowShowing._send_brightness: %s %d%%", key, percent)
        if key:
            dispatch_in_background(self._app, SetBrightness(key=key, percent=percent),
                                   self._done)

    def _on_rotate(self) -> None:
        """A quarter turn; the button waits for the App's answer."""
        key, degrees = self._selection.key, (self._orientation + 90) % 360
        log.info("NowShowing._on_rotate: %s -> %d", key, degrees)
        if key:
            self.rotate.setEnabled(False)
            dispatch_in_background(self._app, SetOrientation(key=key, degrees=degrees),
                                   self._done)

    def _done(self, result: Result) -> None:
        """Said if it failed, then what the App holds."""
        log.info("NowShowing._done: ok=%s %s", result.ok, result.message)
        if not result.ok:
            self._looks.said.emit(result.message)
        self.read()
