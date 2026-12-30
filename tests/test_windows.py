"""Tests of the Kodi windows seen from the addon and of the opening of the full screen interface."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import pytest
import xbmc
import xbmcgui

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.features import browse, manage
from resources.lib.favmanager.kodi import addon, windows
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.window import launcher

ROOT_URL = "plugin://plugin.program.favourites.manager/"
INTERFACE_ID = 13001
VIDEOS_ID = 10025
COMMANDS = launcher.Commands(lambda url: None, lambda action: True)


class Screen:
    """The windows of Kodi: their properties, the one shown and the page in it."""

    def __init__(self) -> None:
        self.properties: dict[int, dict[str, str]] = defaultdict(dict)
        self.current = VIDEOS_ID
        self.folder = ROOT_URL

    def window(self, window_id: int) -> Any:
        """Return a stand-in for ``xbmcgui.Window``."""
        properties = self.properties[window_id]

        class Window:
            """A window with its properties."""

            def getProperty(self, key: str) -> str:  # noqa: N802 - Kodi API
                return properties.get(key, "")

            def setProperty(self, key: str, value: str) -> None:  # noqa: N802 - Kodi API
                properties[key] = value

            def clearProperty(self, key: str) -> None:  # noqa: N802 - Kodi API
                properties.pop(key, None)

        return Window()


@pytest.fixture
def screen(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> Screen:
    """Replace the windows of Kodi."""
    result = Screen()
    monkeypatch.setattr(xbmcgui, "Window", result.window)
    monkeypatch.setattr(xbmcgui, "getCurrentWindowId", lambda: result.current)
    monkeypatch.setattr(xbmc, "getInfoLabel", lambda name: result.folder if name == "Container.FolderPath" else "")
    monkeypatch.setattr(addon, "install_dir", lambda: "addon")
    return result


def test_wait_until_shown_accepts_the_page_of_the_user(screen: Screen) -> None:
    """In any window with pages, with or without the final slash."""
    for window_id in windows.PAGE_WINDOW_IDS:
        screen.current = window_id
        assert windows.wait_until_shown(ROOT_URL.rstrip("/"))


def test_wait_until_shown_ignores_a_widget_and_another_page(screen: Screen, monkeypatch: pytest.MonkeyPatch) -> None:
    """The user did not open the addon."""
    waits: list[int] = []
    monkeypatch.setattr(xbmc, "sleep", waits.append)
    screen.folder = "plugin://plugin.video.x/"

    assert not windows.wait_until_shown(ROOT_URL)
    assert sum(waits) == windows.SHOWN_TIMEOUT_MILLISECONDS
    screen.current = windows.HOME_WINDOW_ID
    assert not windows.wait_until_shown(ROOT_URL)


def test_commands_refresh_the_page_but_not_the_interface(kodi: FakeKodi, screen: Screen) -> None:
    """The interface reads the library by itself."""
    manage.refresh()
    screen.properties[screen.current][windows.INTERFACE_PROPERTY] = "true"
    manage.refresh()

    assert kodi.builtins == ["Container.Refresh"]


@pytest.mark.parametrize(("turned_on", "folder"), [(True, ROOT_URL), (False, ROOT_URL), (True, "plugin://other/")])
def test_settings_open_the_interface_just_turned_on(kodi: FakeKodi, screen: Screen, monkeypatch: pytest.MonkeyPatch, turned_on: bool, folder: str) -> None:
    """The main page, read again, opens it."""
    screen.folder = folder
    monkeypatch.setattr(addon, "open_settings", lambda: turned_on)

    browse.show_settings(Request("/settings"))

    assert kodi.builtins == (["Container.Refresh"] if turned_on and folder == ROOT_URL else [])


@pytest.mark.parametrize("is_turned_off", [False, True])
def test_interface_opens_over_the_home_and_leaves_its_place_to_the_page_when_turned_off(kodi: FakeKodi, screen: Screen, monkeypatch: pytest.MonkeyPatch, is_turned_off: bool) -> None:
    """The page comes back in the window where the user opened the addon."""
    monkeypatch.setattr(launcher.LibraryWindow, "show_library", lambda *_: is_turned_off)

    launcher.open_window(COMMANDS)

    assert kodi.builtins == ["ActivateWindow(10000)", *([f'ActivateWindow({VIDEOS_ID},"{ROOT_URL}",return)'] if is_turned_off else [])]


def test_open_interface_comes_back_to_the_foreground(kodi: FakeKodi, screen: Screen, monkeypatch: pytest.MonkeyPatch) -> None:
    """There is never a second one."""
    monkeypatch.setattr(launcher.LibraryWindow, "show_library", lambda *_: pytest.fail("opened"))
    screen.current = INTERFACE_ID
    windows.note_interface(screen.window(INTERFACE_ID))
    screen.current = VIDEOS_ID

    launcher.open_window(COMMANDS)

    assert kodi.builtins == ["ActivateWindow(10000)", f"ActivateWindow({INTERFACE_ID})"]


def test_closed_interface_is_not_looked_for(kodi: FakeKodi, screen: Screen) -> None:
    """Neither when its script was interrupted and Kodi gave its id to another window."""
    screen.current = INTERFACE_ID
    windows.note_interface(screen.window(INTERFACE_ID))
    windows.forget_interface()
    assert not windows.show_open_interface()

    windows.note_interface(screen.window(INTERFACE_ID))
    screen.properties[INTERFACE_ID].clear()
    assert not windows.show_open_interface()
    assert kodi.builtins == []


def test_unreadable_library_leaves_the_page_where_it_is(kodi: FakeKodi, screen: Screen) -> None:
    """The failure is told over the page, and nothing is opened."""
    (addon.profile_dir() / "library.json").write_text("{", encoding="utf-8")

    with pytest.raises(AddonError):
        launcher.open_window(COMMANDS)

    assert kodi.builtins == []


def test_opener_waits_for_what_was_asked(kodi: FakeKodi) -> None:
    """Until the user comes back, or while Kodi shows that it is busy."""
    opener = windows.Opener()
    assert not opener.is_opening()
    opener.note()
    assert opener.is_opening()
    opener.forget()
    assert not opener.is_opening()
    kodi.true_conditions.add(windows.OPENING_CONDITION)
    assert opener.is_opening()
