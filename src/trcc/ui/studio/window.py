"""studio's window: a short menu, the cooler's screen, one page.

Everything shown comes from the App over the Command bus, like every UI.
Closing it closes this window only -- the App, and the panels, keep going.
"""
from __future__ import annotations

import logging
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.commands import ControlCenterSnapshot, GetPlatformInfo, ListDevices
from ...core.events import LanguageChanged
from ...core.i18n import tr
from ..bus_bridge import BusBridge
from ..device_selection import DeviceSelection
from ..presentation.device_choice import DeviceChoice
from ..qt_words import retranslate, say
from ..ui_state import UiStateStore
from . import look as style
from .looks import GETTING, Looks
from .pages import Home, Themes
from .preview import NowShowing

if TYPE_CHECKING:
    from ...core.events import DeviceConnected, DeviceDisconnected, ErrorOccurred
    from ...core.ports import CommandBus

log = logging.getLogger(__name__)

_PAGE = "studio_page"
#: How long a notice stays.
NOTICE_MS = 9000


class StudioWindow(QWidget):
    """Menu | the cooler's screen | the page."""

    def __init__(self, app: CommandBus) -> None:
        super().__init__(None, Qt.WindowType.Window)
        log.info("StudioWindow: building")
        self.setWindowTitle("TRCC")
        style.ground(self, style.WHITE)
        self._app = app
        self._bus = BusBridge(app.events)
        self._selection = DeviceSelection(self)
        self._ui_state = UiStateStore(Path(app.dispatch(GetPlatformInfo()).config_dir))
        #: The device on screen: the one last used in any window.
        self._choice = DeviceChoice(self._ui_state.load().last_device_key,
                                    self._ui_state.set_last_device_key)
        self.looks = Looks(app, self._bus, self._selection, self)

        self.now = NowShowing(app, self._bus, self._selection, self.looks, self)
        self.home = Home(app, self._bus, self.looks, self)
        self.themes = Themes(self.looks, self)
        self._pages: dict[str, QWidget] = {"Home": self.home, "Themes": self.themes}
        self._stack = QStackedWidget(self)
        for page in self._pages.values():
            self._stack.addWidget(page)
        self.menu: dict[str, QPushButton] = {}

        self.notice = QLabel(self)
        self.notice.setWordWrap(True)
        self.notice.setStyleSheet(style.NOTICE)
        self.notice.hide()
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.setInterval(NOTICE_MS)
        self._notice_timer.timeout.connect(self.notice.hide)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.addWidget(self._stack, 1)
        held = QVBoxLayout()
        held.setContentsMargins(16, 0, 40, 20)
        held.addWidget(self.notice)
        right.addLayout(held)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._sidebar())
        row.addWidget(self.now)
        row.addLayout(right, 1)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(1160, 740)
        self.resize(1320, 800)

        queued = Qt.ConnectionType.QueuedConnection
        self._bus.frames_resumed.connect(self.now.preview.refresh)
        self._bus.follow_previews(self.now.preview)
        self._bus.device_connected.connect(self._on_connected, type=queued)
        self._bus.device_disconnected.connect(self._on_disconnected, type=queued)
        self._bus.error_occurred.connect(self._on_error, type=queued)
        self._bus.app_settings_changed.connect(self._on_app_settings, type=queued)
        self.home.more.connect(self._on_more)
        self.looks.said.connect(self.say_notice)

        self._set_language(app.dispatch(ControlCenterSnapshot()).language)
        self.show_page("Home")
        self._go(self._choice.opened(self._attached()))
        self.looks.refresh()

    def _sidebar(self) -> QWidget:
        """The name, the pages, and whether the cooler is there."""
        log.debug("StudioWindow._sidebar")
        side = QWidget(self)
        side.setFixedWidth(200)
        style.ground(side, style.MIST)
        column = QVBoxLayout(side)
        column.setContentsMargins(16, 28, 16, 24)
        column.setSpacing(4)
        name = style.words(QLabel("TRCC", side), 20, weight=700)
        name.setContentsMargins(14, 0, 0, 18)
        column.addWidget(name)
        for page in self._pages:
            button = say(QPushButton(side), page)
            button.setCheckable(True)
            button.setMinimumHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(style.NAV)
            button.setProperty(_PAGE, page)
            button.clicked.connect(self._on_menu)
            column.addWidget(button)
            self.menu[page] = button
        column.addStretch(1)
        #: Shown only with more than one screen to choose from.
        self.devices = QComboBox(side)
        self.devices.setAccessibleName("Cooler")
        self.devices.setStyleSheet(style.COMBO)
        self.devices.activated.connect(self._on_device_picked)
        column.addWidget(self.devices)
        self._dot = QLabel("●", side)
        self.status = style.words(QLabel(side), 13, style.MUTED)
        line = QHBoxLayout()
        line.setContentsMargins(14, 8, 0, 0)
        line.setSpacing(8)
        line.addWidget(self._dot)
        line.addWidget(self.status, 1)
        column.addLayout(line)
        return side

    # ── Pages ──────────────────────────────────────────────────────────

    def show_page(self, name: str) -> None:
        """*name*'s page, its menu entry lit."""
        log.info("StudioWindow.show_page: %s", name)
        self._stack.setCurrentWidget(self._pages[name])
        for page, button in self.menu.items():
            button.setChecked(page == name)

    def _on_menu(self) -> None:
        button = self.sender()
        log.debug("StudioWindow._on_menu")
        if button is not None:
            self.show_page(str(button.property(_PAGE)))

    def _on_more(self) -> None:
        log.debug("StudioWindow._on_more")
        self.show_page("Themes")

    # ── The device ─────────────────────────────────────────────────────

    def _attached(self) -> dict[str, str]:
        """The screens attached now, key -> kind; the picker lists them.  An
        LED controller has no screen, so this window does not offer it."""
        found = {d.key: d for d in self._app.dispatch(ListDevices()).devices
                 if d.kind == "lcd"}
        log.debug("StudioWindow._attached: %s", list(found))
        self.devices.clear()
        for key, device in found.items():
            self.devices.addItem(device.product or key, key)
        self.devices.setVisible(len(found) > 1)
        return {key: device.kind for key, device in found.items()}

    def _go(self, key: str | None) -> None:
        """Show *key*'s screen; None leaves the window as it is."""
        log.info("StudioWindow._go: %r", key)
        if key is not None:
            self._selection.set_key(key)
        self.devices.setCurrentIndex(self.devices.findData(self._selection.key))
        self._say_status()

    def _say_status(self) -> None:
        connected = any(d.connected for d in self._app.dispatch(ListDevices()).devices
                        if d.key == self._selection.key)
        log.debug("StudioWindow._say_status: connected=%s", connected)
        style.words(self._dot, 11, "#5e9474" if connected else "#b9bfba")
        self.status.setText(tr("Cooler connected" if connected else "No cooler connected",
                               self._lang))

    def _on_connected(self, event: DeviceConnected) -> None:
        log.info("StudioWindow._on_connected: %s", event.key)
        self._go(self._choice.connected(event.key, self._attached()))
        if event.key == self._selection.key:
            self.looks.refresh()        # its real size is known only now
            self.now.read()

    def _on_disconnected(self, event: DeviceDisconnected) -> None:
        log.info("StudioWindow._on_disconnected: %s", event.key)
        attached = self._attached()
        attached.pop(event.key, None)
        self._go(self._choice.disconnected(event.key, attached))

    def _on_device_picked(self, index: int) -> None:
        log.info("StudioWindow._on_device_picked: %d", index)
        self._go(self._choice.picked(str(self.devices.itemData(index))))

    # ── What is said ───────────────────────────────────────────────────

    def say_notice(self, text: str) -> None:
        """*text* where the user is looking; "" takes it back.  It goes by
        itself after a while -- but a download is said until it ends."""
        log.info("StudioWindow.say_notice: %r", text)
        self.notice.setText(tr(text, self._lang) if text else "")
        self.notice.setVisible(bool(text))
        if text == GETTING:
            self._notice_timer.stop()
        else:
            self._notice_timer.start()

    def _on_error(self, event: ErrorOccurred) -> None:
        log.info("StudioWindow._on_error: [%s] %s", event.kind, event.message)
        self.say_notice(event.message)

    def _on_app_settings(self, event: object) -> None:
        """An App setting changed in some UI: a new language, or the unit."""
        log.debug("StudioWindow._on_app_settings: %s", type(event).__name__)
        if isinstance(event, LanguageChanged):
            self._set_language(event.language)
        else:
            self.home.read()

    def _set_language(self, lang: str) -> None:
        """Every word on the window in *lang*."""
        log.info("StudioWindow._set_language: %s", lang)
        self._lang = lang
        retranslate(self, partial(tr, lang=lang))
        self.home.set_language(lang)
        self.themes.set_language(lang)
        self._say_status()

    def showEvent(self, event: QShowEvent) -> None:
        """No control wears the focus ring until Tab is pressed."""
        log.debug("StudioWindow.showEvent")
        super().showEvent(event)
        self.setFocus()

    def closeEvent(self, event: QCloseEvent) -> None:
        """This window only: the App keeps the panels playing.  The event loop
        is ended so the face's teardown runs."""
        log.info("StudioWindow.closeEvent: closing studio -- the App keeps going")
        event.accept()
        if (qapp := QApplication.instance()) is not None:
            qapp.quit()
