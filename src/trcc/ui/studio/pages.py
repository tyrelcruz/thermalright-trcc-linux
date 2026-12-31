"""studio's pages: Home and Themes."""
from __future__ import annotations

import logging
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.commands import ControlCenterSnapshot, ReadSensors
from ...core.i18n import tr
from ...core.logs import per_frame
from ..qt_words import say
from . import look as style
from .gallery import Gallery
from .names import headline

if TYPE_CHECKING:
    from ...core.events import SensorsUpdated
    from ...core.models import HardwareMetrics
    from ...core.ports import CommandBus
    from ..bus_bridge import BusBridge
    from .looks import Looks

log = logging.getLogger(__name__)
frame_log = per_frame(__name__)

QUICK = 4
ALL = "All"
_GROUP = "studio_group"


class _Card(QFrame):
    """One reading: what it is, the number, a line under it."""

    def __init__(self, name: str, colors: tuple[str, str], parent: QWidget) -> None:
        super().__init__(parent)
        log.debug("_Card: %s", name)
        back, ink = colors
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card {{ background: {back}; border-radius: 20px; }}")
        self.value = style.words(QLabel("–", self), 36, ink, 600)
        self.note = style.words(QLabel(" ", self), 14, ink)
        column = QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(4)
        column.addWidget(style.words(say(QLabel(self), name), 15, ink, 600))
        column.addWidget(self.value)
        column.addWidget(self.note)

    def show_reading(self, value: str, note: str) -> None:
        frame_log.debug("_Card.show_reading: %s %s", value, note)
        self.value.setText(value)
        self.note.setText(note)


class Home(QWidget):
    """How the PC is doing, and a few looks to try."""

    more = Signal()

    def __init__(self, app: CommandBus, bus: BusBridge, looks: Looks,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        log.info("Home: built")
        self._app = app
        self._looks = looks
        self._lang = "en"
        self.headline = style.words(QLabel(self), 30, weight=700)
        self.headline.setWordWrap(True)
        self.cards = [_Card(name, colors, self) for name, colors in
                      zip(("Processor", "Graphics", "Memory", "Storage"), style.CARDS,
                          strict=True)]
        grid = QGridLayout()
        grid.setSpacing(14)
        for at, card in enumerate(self.cards):
            grid.addWidget(card, at // 2, at % 2)
        #: The row over the suggestions; gone with them when there are none.
        self.suggest = QWidget(self)
        more = say(QPushButton(self.suggest), "See all themes")
        more.setStyleSheet(style.LINK)
        more.setMinimumHeight(44)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(self.more)
        row = QHBoxLayout(self.suggest)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(style.words(say(QLabel(self.suggest), "Try a new look"), 20, weight=600))
        row.addStretch(1)
        row.addWidget(more)
        self.gallery = Gallery(columns=QUICK, named=False, parent=self)
        self.gallery.picked.connect(looks.use)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 40, 40, 24)
        column.setSpacing(18)
        column.addWidget(self.headline)
        column.addLayout(grid)
        column.addWidget(self.suggest)
        column.addWidget(self.gallery)
        column.addStretch(1)

        looks.listed.connect(self._on_listed)
        looks.shown.connect(self._on_shown)
        bus.sensors_updated.connect(self._on_sensors,
                                    type=Qt.ConnectionType.QueuedConnection)

    def set_language(self, lang: str) -> None:
        """The language for the lines made at the moment."""
        log.debug("Home.set_language: %s", lang)
        self._lang = lang
        self.read()

    def read(self) -> None:
        """The readings now, rather than at the next broadcast."""
        log.debug("Home.read")
        unit = self._app.dispatch(ControlCenterSnapshot()).temp_unit
        self._show(self._app.dispatch(ReadSensors()).metrics, unit)

    def _on_sensors(self, event: SensorsUpdated) -> None:
        frame_log.debug("Home._on_sensors")
        if self.isVisible():
            self._show(event.metrics, event.temp_unit)

    def showEvent(self, event: object) -> None:
        """Back on screen: the readings it did not follow while hidden."""
        log.debug("Home.showEvent: %s", type(event).__name__)
        self.read()

    def _show(self, metrics: HardwareMetrics, unit: str) -> None:
        """A reading of 0 is a sensor that is not there: a dash."""
        frame_log.debug("Home._show: unit=%s", unit)
        say_now = partial(tr, lang=self._lang)
        busy = say_now("{percent}% busy")
        self.headline.setText(say_now(headline(metrics, unit)))
        cpu, gpu, memory, storage = self.cards
        for card, temp, percent in ((cpu, metrics.cpu_temp, metrics.cpu_percent),
                                    (gpu, metrics.gpu_temp, metrics.gpu_usage),
                                    (storage, metrics.disk_temp, metrics.disk_activity)):
            card.show_reading(f"{temp:.0f}°{unit}" if temp > 0 else "–",
                              busy.format(percent=f"{percent:.0f}"))
        memory.show_reading(
            f"{metrics.mem_percent:.0f}%" if metrics.mem_percent > 0 else "–",
            say_now("{size} GB free").format(size=f"{metrics.mem_available / 1000:.1f}"))

    def _on_listed(self) -> None:
        log.debug("Home._on_listed")
        self.suggest.setVisible(bool(self._looks.all))
        self.gallery.show_looks(self._looks.quick(QUICK), self._looks.current)

    def _on_shown(self) -> None:
        log.debug("Home._on_shown")
        self.gallery.light(self._looks.current)


class Themes(QWidget):
    """Every look, by group.  One click puts it on the cooler."""

    def __init__(self, looks: Looks, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        log.info("Themes: built")
        self._looks = looks
        self._lang = "en"
        self.group = ALL
        self.pills: dict[str, QPushButton] = {}
        self._pill_grid = QGridLayout()
        self._pill_grid.setSpacing(8)
        self._pill_grid.setColumnStretch(4, 1)
        self.empty = style.words(QLabel(self), 15, style.MUTED)
        self.empty.setWordWrap(True)
        self.gallery = Gallery(parent=self)
        self.gallery.picked.connect(looks.use)
        body = QWidget(self)
        style.ground(body, style.WHITE)
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 12, 24)
        inner.addWidget(self.gallery)
        inner.addStretch(1)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(style.SCROLL)
        self._scroll.setWidget(body)
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 40, 28, 0)
        column.setSpacing(18)
        column.addWidget(style.words(say(QLabel(self), "Themes"), 30, weight=700))
        column.addLayout(self._pill_grid)
        column.addWidget(self.empty, 1, Qt.AlignmentFlag.AlignTop)
        column.addWidget(self._scroll, 1)
        looks.listed.connect(self._on_listed)
        looks.shown.connect(self._on_shown)

    def set_language(self, lang: str) -> None:
        """The language for the group buttons, which are made later."""
        log.debug("Themes.set_language: %s", lang)
        self._lang = lang

    def _on_listed(self) -> None:
        """Another list: its groups, and what is in the one picked."""
        groups = [ALL, *self._looks.groups] if self._looks.all else []
        log.info("Themes._on_listed: %s", groups)
        for pill in self.pills.values():
            self._pill_grid.removeWidget(pill)
            pill.hide()
            pill.deleteLater()
        self.pills = {}
        for at, group in enumerate(groups):
            pill = say(QPushButton(self), group)
            pill.setText(tr(group, self._lang))
            pill.setCheckable(True)
            pill.setMinimumHeight(40)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setStyleSheet(style.PILL)
            pill.setProperty(_GROUP, group)
            pill.clicked.connect(self._on_pill)
            self._pill_grid.addWidget(pill, at // 4, at % 4)
            self.pills[group] = pill
        if self.group not in groups:
            self.group = ALL
        self.empty.setText(tr(
            "Your themes are still downloading. They appear here when they are ready."
            if self._looks.has_device else
            "Themes appear here once your cooler is connected.", self._lang))
        self.empty.setVisible(not groups)
        self._scroll.setVisible(bool(groups))
        self._fill()

    def _on_pill(self) -> None:
        pill = self.sender()
        self.group = ALL if pill is None else str(pill.property(_GROUP))
        log.info("Themes._on_pill: %s", self.group)
        self._fill()
        self._scroll.verticalScrollBar().setValue(0)

    def _fill(self) -> None:
        """The picked group's looks, its button lit."""
        log.debug("Themes._fill: %s", self.group)
        for group, pill in self.pills.items():
            pill.setChecked(group == self.group)
        self.gallery.show_looks(
            [look for look in self._looks.all if self.group in (ALL, look.group)],
            self._looks.current)

    def _on_shown(self) -> None:
        log.debug("Themes._on_shown")
        self.gallery.light(self._looks.current)
