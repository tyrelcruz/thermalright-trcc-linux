"""A gallery of looks: rounded pictures, as many to a row as fit.

A tile loads its picture the first time it is painted, so a list of three
hundred opens at once and only what is scrolled to is read.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import QAbstractButton, QWidget

from ...core.logs import per_frame
from . import look as style
from .looks import Look

log = logging.getLogger(__name__)
#: A tile paints on every scroll and hover.
frame_log = per_frame(__name__)

GAP = 14
#: Room round the picture for the ring that marks the chosen one.
RING = 5
RADIUS = 18
NAME_HEIGHT = 28


class LookTile(QAbstractButton):
    """One look: its picture, and its name under it."""

    def __init__(self, look: Look, named: bool, parent: QWidget) -> None:
        super().__init__(parent)
        log.debug("LookTile: %s", look.id)
        self.look = look
        self._named = named
        self._picture: QPixmap | None = None
        self.setText(look.name)
        self.setAccessibleName(look.name)
        self.setToolTip(look.name)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        log.debug("LookTile.sizeHint")
        return QSize(140, 140 + (NAME_HEIGHT if self._named else 0))

    def paintEvent(self, event: QPaintEvent) -> None:
        """The picture in a rounded square, ringed when it is on the panel."""
        frame_log.debug("LookTile.paintEvent: %s", self.look.id)
        if self._picture is None:
            self._picture = QPixmap(self.look.picture)
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        side = self.width() - 2 * RING
        box = QRectF(RING, RING, side, side)
        shape = QPainterPath()
        shape.addRoundedRect(box, RADIUS, RADIUS)
        painter.fillPath(shape, QColor(style.PALE))
        if not self._picture.isNull():
            # Filled, never stretched: the middle of a picture that is not square.
            scale = max(side / self._picture.width(), side / self._picture.height())
            cut = side / scale
            source = QRectF((self._picture.width() - cut) / 2,
                            (self._picture.height() - cut) / 2, cut, cut)
            painter.save()
            painter.setClipPath(shape)
            painter.drawPixmap(box, self._picture, source)
            painter.restore()
        if self.isChecked() or self.hasFocus() or self.underMouse():
            color = style.SAGE if self.isChecked() else "#a9c6b4"
            painter.setPen(QPen(QColor(color), 3))
            painter.drawRoundedRect(box.adjusted(-3, -3, 3, 3), RADIUS + 3, RADIUS + 3)
        if self._named:
            font = self.font()
            font.setPixelSize(14)
            painter.setFont(font)
            painter.setPen(QColor(style.INK))
            painter.drawText(QRectF(RING + 2, self.height() - NAME_HEIGHT, side - 4, NAME_HEIGHT),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                             painter.fontMetrics().elidedText(
                                 self.text(), Qt.TextElideMode.ElideRight, int(side) - 4))
        painter.end()


class Gallery(QWidget):
    """The tiles, laid out to the width there is."""

    picked = Signal(object)                 # Look

    def __init__(self, *, least: int = 132, columns: int = 0, named: bool = True,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        log.debug("Gallery: least=%d columns=%d named=%s", least, columns, named)
        self._least = least
        #: A fixed number to a row, or 0 for as many as fit.
        self._fixed = columns
        self._named = named
        self.tiles: list[LookTile] = []

    def show_looks(self, looks: Sequence[Look], current: str) -> None:
        """These, with *current* lit."""
        log.info("Gallery.show_looks: %d", len(looks))
        for tile in self.tiles:
            tile.hide()
            tile.deleteLater()
        self.tiles = [LookTile(look, self._named, self) for look in looks]
        for tile in self.tiles:
            tile.clicked.connect(self._on_tile)
            tile.show()
        self.light(current)
        self._place()

    def light(self, current: str) -> None:
        """Ring the tile the panel shows, and no other."""
        log.debug("Gallery.light: %r", current)
        for tile in self.tiles:
            tile.setChecked(bool(current) and tile.look.id == current)

    def _on_tile(self) -> None:
        """A click.  Qt lit the tile itself; undone, because a tile lights
        when the App says the panel shows it."""
        tile = self.sender()
        if isinstance(tile, LookTile):
            log.info("Gallery._on_tile: %s", tile.look.id)
            tile.setChecked(not tile.isChecked())
            self.picked.emit(tile.look)

    @property
    def columns(self) -> int:
        """How many to a row at this width."""
        frame_log.debug("Gallery.columns: width=%d", self.width())
        return self._fixed or max(1, (self.width() + GAP) // (self._least + GAP))

    def _place(self) -> None:
        """Every tile where it goes, and the height they need."""
        columns = self.columns
        width = max(1, (self.width() - GAP * (columns - 1)) // columns)
        height = width + (NAME_HEIGHT if self._named else 0)
        frame_log.debug("Gallery._place: %d column(s) of %dx%d", columns, width, height)
        for at, tile in enumerate(self.tiles):
            row, column = divmod(at, columns)
            tile.setGeometry(column * (width + GAP), row * (height + GAP), width, height)
        rows = -(-len(self.tiles) // columns)
        self.setFixedHeight(max(0, rows * (height + GAP) - GAP))

    def resizeEvent(self, event: QResizeEvent) -> None:
        frame_log.debug("Gallery.resizeEvent: %s", event.size().toTuple())
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._place()
