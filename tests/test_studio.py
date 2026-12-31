"""studio (``ui/studio``) -- the white window: a menu, the live panel, a page.

What matters to the person using it: it shows what the App holds, a click
changes the panel, a change made elsewhere shows here, a failure is said in
the window, and closing it leaves the panel alone.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import show_a_theme
from tests.mock_platform import MockPlatform
from trcc.adapters.render.qt import QtRenderer
from trcc.app import App
from trcc.core.commands import (
    ConnectDevice,
    DisconnectDevice,
    LcdSnapshot,
    SetBrightness,
    SetOrientation,
)
from trcc.core.models import HardwareMetrics
from trcc.core.results import LcdSnapshotResult, Result
from trcc.ui.studio import names

_KEY = "0402:3922"


# ── Plain words (no Qt) ──────────────────────────────────────────────────


def test_catalog_ids_read_as_names() -> None:
    assert names.background_name("e050", "Nature") == "Nature 50"
    assert names.background_name("odd", "Nature") == "odd"
    assert names.theme_name("Theme2") == "Theme 2"
    assert names.theme_name("My Theme2") == "My Theme2"


@pytest.mark.parametrize(("cpu", "gpu", "unit", "said"), [
    (50, 60, "C", "Your PC is running cool"),
    (80, 60, "C", "Your PC is running warm"),
    (50, 91, "C", "Your PC is running hot"),
    (140, 120, "F", "Your PC is running cool"),     # 60°C, not 140
    (0, 0, "C", "Your PC"),                         # no sensor is not "cool"
])
def test_the_headline_follows_the_hotter_chip(
        cpu: float, gpu: float, unit: str, said: str) -> None:
    assert names.headline(HardwareMetrics(cpu_temp=cpu, gpu_temp=gpu), unit) == said


def test_what_the_panel_shows_in_words() -> None:
    catalog = {"e050": "Nature 50"}

    def said(**fields: Any) -> str:
        return names.showing(LcdSnapshotResult(ok=True, **fields), catalog)

    assert said(current_theme="/x/Theme2") == "Theme 2"
    assert said(current_theme="/x/Theme2", background_file="/w/e050.mp4") == "Nature 50"
    assert said(current_theme="/x/Theme2", background_file="/me/cat.png") == "Your background"
    assert said(display_source="screencast") == "Your desktop"
    assert said() == ""


def test_a_failed_download_says_what_to_do_and_no_url() -> None:
    assert names.trouble("Cloud download failed: http://x/e050.mp4") == (
        "That look could not be downloaded. Check your internet connection and try again.")
    assert names.trouble("Theme not found") == "Theme not found"


# ── The window ───────────────────────────────────────────────────────────


@pytest.fixture
def app(tmp_path: Path, qtbot: Any) -> Iterator[App]:
    built = App(MockPlatform([{"vid": "0402", "pid": "3922", "fbl": 100}], tmp_path),
                renderer=QtRenderer())
    yield built
    built.close()


@pytest.fixture
def window(app: App, qtbot: Any) -> Any:
    from trcc.ui.studio.window import StudioWindow

    _install_themes(app, "Theme1", "Theme2")
    assert app.dispatch(ConnectDevice(key=_KEY)).ok
    show_a_theme(app, _KEY)
    win = StudioWindow(app)
    qtbot.addWidget(win)
    win.show()
    return win


def _install_themes(app: App, *folders: str) -> None:
    """Installed 320x320 themes, each a plain picture."""
    from PySide6.QtGui import QColor, QImage

    for at, name in enumerate(folders):
        folder = app.platform.paths().theme_dir(320, 320) / name
        folder.mkdir(parents=True)
        (folder / "trcc.json").write_text(
            '{"name": "%s", "width": 320, "height": 320, "elements": []}' % name,
            encoding="utf-8")
        picture = QImage(320, 320, QImage.Format.Format_RGB32)
        picture.fill(QColor(40 + 60 * at, 90, 60))
        assert picture.save(str(folder / "00.png"))


def test_opening_changes_nothing_on_the_panel(app: App, qtbot: Any) -> None:
    from trcc.ui.studio.window import StudioWindow

    assert app.dispatch(ConnectDevice(key=_KEY)).ok
    show_a_theme(app, _KEY)
    app.dispatch(SetBrightness(key=_KEY, percent=2))    # below the slider's end
    before = app.dispatch(LcdSnapshot(key=_KEY))
    win = StudioWindow(app)
    qtbot.addWidget(win)
    win.show()
    qtbot.wait(300)                                     # past the slider's settle
    assert app.dispatch(LcdSnapshot(key=_KEY)) == before


def test_it_opens_on_home_with_the_cooler_in_view(window: Any) -> None:
    assert list(window.menu) == ["Home", "Themes"]
    assert window.menu["Home"].isChecked() and window.home.isVisible()
    assert window._selection.key == _KEY
    assert window.status.text() == "Cooler connected"
    assert window.home.suggest.isVisible() and window.home.gallery.tiles
    assert not window.devices.isVisible()               # one cooler: no picker


def test_a_click_puts_the_theme_on_and_the_app_lights_it(
        window: Any, app: App, qtbot: Any) -> None:
    """MUTATION CHECK: drop ``self._read_current()`` from ``Looks._used`` and
    the ``theme_loaded`` hookup and nothing lights."""
    window.menu["Themes"].click()
    tile = next(t for t in window.themes.gallery.tiles if t.look.name == "Theme 2")
    tile.click()
    assert not tile.isChecked()                         # not until the App says so
    qtbot.waitUntil(tile.isChecked)
    assert Path(app.dispatch(LcdSnapshot(key=_KEY)).current_theme or "").name == "Theme2"
    assert window.now.title.text() == "Theme 2"
    lit = [t.look.name for t in window.themes.gallery.tiles if t.isChecked()]
    assert lit == ["Theme 2"]


def test_a_group_button_shows_only_its_group(window: Any) -> None:
    from trcc.ui.studio.looks import STARTERS

    window.menu["Themes"].click()
    window.themes.pills[STARTERS].click()
    assert [t.look.name for t in window.themes.gallery.tiles] == ["Theme 1", "Theme 2"]
    assert [g for g, p in window.themes.pills.items() if p.isChecked()] == [STARTERS]


def test_the_controls_reach_the_panel(window: Any, app: App, qtbot: Any) -> None:
    window.now.slider.setValue(60)
    window.now.rotate.click()

    def held() -> bool:
        now = app.dispatch(LcdSnapshot(key=_KEY))
        return (now.brightness, now.orientation) == (60, 90)

    qtbot.waitUntil(held)
    qtbot.waitUntil(lambda: window.now._degrees.text() == "90°")
    qtbot.waitUntil(window.now.rotate.isEnabled)


def test_a_change_from_another_ui_shows_here(window: Any, app: App, qtbot: Any) -> None:
    """MUTATION CHECK: drop ``bus.settings_changed`` from ``NowShowing``."""
    app.dispatch(SetBrightness(key=_KEY, percent=35))
    app.dispatch(SetOrientation(key=_KEY, degrees=180))
    qtbot.waitUntil(lambda: window.now.slider.value() == 35)
    qtbot.waitUntil(lambda: window.now._degrees.text() == "180°")


def test_a_failed_click_is_said_in_the_window(window: Any) -> None:
    window.looks._used(Result(ok=False, message="Theme not found"))
    assert window.notice.isVisible() and window.notice.text() == "Theme not found"


def test_a_download_is_said_until_it_ends(window: Any) -> None:
    from trcc.ui.studio.looks import GETTING

    window.say_notice(GETTING)
    assert window.notice.isVisible() and not window._notice_timer.isActive()
    window.say_notice("")
    assert not window.notice.isVisible()


def test_unplugging_and_plugging_back(window: Any, app: App, qtbot: Any) -> None:
    app.dispatch(DisconnectDevice(key=_KEY))
    qtbot.waitUntil(lambda: window.status.text() == "No cooler connected")
    assert not window.now.slider.isEnabled() and not window.now.rotate.isEnabled()
    assert app.dispatch(ConnectDevice(key=_KEY)).ok
    qtbot.waitUntil(lambda: window.status.text() == "Cooler connected")
    qtbot.waitUntil(window.now.slider.isEnabled)


def test_with_no_cooler_it_says_so(app: App, qtbot: Any) -> None:
    from trcc.ui.studio.window import StudioWindow

    win = StudioWindow(app)
    qtbot.addWidget(win)
    win.show()
    assert win.status.text() == "No cooler connected"
    assert win.now.preview._label.text() == "Connect your cooler and it shows up here."
    assert not win.home.suggest.isVisible()
    win.menu["Themes"].click()
    assert win.themes.empty.isVisible()
    assert win.themes.empty.text() == "Themes appear here once your cooler is connected."


def test_a_cooler_whose_themes_are_not_here_yet(app: App, qtbot: Any) -> None:
    """Connected, nothing downloaded: said so, and never by its USB id."""
    from trcc.ui.studio.window import StudioWindow

    assert app.dispatch(ConnectDevice(key=_KEY)).ok
    win = StudioWindow(app)
    qtbot.addWidget(win)
    win.show()
    assert win.themes.empty.text() == (
        "Your themes are still downloading. They appear here when they are ready.")
    assert _KEY not in win.now.preview._label.text()


def test_closing_leaves_the_panel_playing(window: Any, app: App) -> None:
    before = app.dispatch(LcdSnapshot(key=_KEY))
    window.close()
    assert app.devices[_KEY].is_connected
    assert app.dispatch(LcdSnapshot(key=_KEY)) == before
