"""Looks -- everything a click can put on the panel, once, for both pages.

The device's themes (``ListThemes``) and the hosted backgrounds
(``ListCloudThemes``) as one list.  Home shows a few and Themes shows them
all; which one is lit is the App's answer (``LcdSnapshot``), read again
whenever any UI changes it.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Qt, Signal

from ...core.commands import (
    DeviceCanvas,
    LcdSnapshot,
    ListCloudThemes,
    ListThemes,
    LoadCloudTheme,
    LoadTheme,
)
from ..qt_background import dispatch_in_background
from .names import background_name, showing, theme_name, trouble

if TYPE_CHECKING:
    from ...core.commands import Command
    from ...core.ports import CommandBus
    from ..bus_bridge import BusBridge
    from ..device_selection import DeviceSelection

log = logging.getLogger(__name__)

#: The groups that are not the catalog's: the installed themes, the user's.
STARTERS, MINE = "Starters", "My themes"
#: Said while a hosted look downloads, until the App answers.
GETTING = "Getting it ready…"
#: Home's suggestions, best first: calm pictures that keep the numbers legible.
QUICK_IDS = ("e050", "e040", "e030", "e015", "d001", "a010")


@dataclass(frozen=True, slots=True)
class Look:
    """One thing to put on the panel.  ``id`` is a theme's folder, or a
    hosted background's catalog id (``hosted``)."""
    id: str
    name: str
    group: str
    picture: str
    hosted: bool


class Looks(QObject):
    """The looks for the picked device, and the one it shows."""

    #: The list changed: another device, or its themes arrived.
    listed = Signal()
    #: What the panel shows changed; read ``current`` and ``title``.
    shown = Signal()
    #: Words for the person: a download under way, or why a click failed.
    #: "" takes them back.
    said = Signal(str)

    def __init__(self, app: CommandBus, bus: BusBridge, selection: DeviceSelection,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        log.info("Looks: built")
        self._app = app
        self._selection = selection
        self.all: list[Look] = []
        self.groups: list[str] = []
        self.current = ""
        self.title = ""
        #: Whether a cooler is picked: no looks then means "not here yet".
        self.has_device = False
        queued = Qt.ConnectionType.QueuedConnection
        selection.changed.connect(self.refresh)
        for signal in (bus.data_installed, bus.themes_changed):
            signal.connect(self.refresh, type=queued)
        for signal in (bus.theme_loaded, bus.settings_changed, bus.video_stopped,
                       bus.screencast_started, bus.screencast_stopped):
            signal.connect(self._on_device_event, type=queued)

    def refresh(self, *_event: object) -> None:
        """List them again for the picked device."""
        key = self._selection.key
        canvas = self._app.dispatch(DeviceCanvas(key=key)) if key else None
        self.has_device = bool(key)
        self.all, self.groups = [], []
        if canvas is not None and canvas.ok:
            self._list((canvas.width, canvas.height))
        log.info("Looks.refresh: %r -> %d look(s) in %s", key, len(self.all), self.groups)
        self.listed.emit()
        self._read_current()

    def _list(self, size: tuple[int, int]) -> None:
        """The themes first, then the catalog's groups in its own order."""
        themes = self._app.dispatch(ListThemes(resolution=size)).themes
        catalog = self._app.dispatch(ListCloudThemes(resolution=size))
        log.debug("Looks._list: %s -> %d theme(s), %d hosted", size, len(themes),
                  len(catalog.themes))
        self.all = [
            Look(str(Path(t.path).resolve()), theme_name(t.name),
                 MINE if t.origin == "user" else STARTERS, t.preview, False)
            for t in themes
        ] + [
            Look(t.id, background_name(t.id, t.category_name), t.category_name,
                 t.preview, True)
            for t in catalog.themes if t.preview
        ]
        self.groups = list(dict.fromkeys(look.group for look in self.all))

    def quick(self, count: int) -> list[Look]:
        """*count* suggestions for Home, filled up from the list when this
        panel's size lacks some."""
        by_id = {look.id: look for look in self.all}
        picked = [by_id[i] for i in QUICK_IDS if i in by_id]
        rest = [look for look in self.all if look not in picked]
        log.debug("Looks.quick: %d suggested, %d others", len(picked), len(rest))
        return (picked + rest)[:count]

    def use(self, look: Look) -> None:
        """Put *look* on the panel -- off the GUI thread, since a hosted one
        downloads first."""
        key = self._selection.key
        log.info("Looks.use: %s (hosted=%s) on %r", look.id, look.hosted, key)
        if not key:
            return
        self.said.emit(GETTING if look.hosted else "")
        command: Command[Any] = (LoadCloudTheme(key=key, theme_id=look.id) if look.hosted
                                 else LoadTheme(key=key, path=Path(look.id)))
        dispatch_in_background(self._app, command, self._used)

    def _used(self, result: Any) -> None:
        """The App's answer: said if it failed; the light, either way."""
        log.info("Looks._used: ok=%s %s", result.ok, result.message)
        self.said.emit("" if result.ok else trouble(result.message))
        self._read_current()

    def _on_device_event(self, event: object) -> None:
        """Something changed on a device, from any UI."""
        log.debug("Looks._on_device_event: %s", type(event).__name__)
        if getattr(event, "key", None) == self._selection.key:
            self._read_current()

    def _read_current(self) -> None:
        """What the panel shows now, as the App says."""
        key = self._selection.key
        self.current = self.title = ""
        if key:
            snapshot = self._app.dispatch(LcdSnapshot(key=key))
            hosted = {look.id: look.name for look in self.all if look.hosted}
            self.title = showing(snapshot, hosted)
            if snapshot.display_source == "background":
                if snapshot.background_file:
                    stem = Path(snapshot.background_file).stem
                    self.current = stem if stem in hosted else ""
                elif snapshot.current_theme:
                    self.current = str(Path(snapshot.current_theme).resolve())
        log.debug("Looks._read_current: %r shows %r (%s)", key, self.current, self.title)
        self.shown.emit()
