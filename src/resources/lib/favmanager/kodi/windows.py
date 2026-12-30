"""Kodi windows seen from the addon: which one is shown, how to open a page, and where the full screen interface is."""

from __future__ import annotations

import time

import xbmc
import xbmcgui

from resources.lib.favmanager.kodi import addon

HOME_WINDOW_ID = 10000
PROGRAMS_WINDOW_ID = 10001
# Windows of Kodi that show the pages of the addons: programs, pictures, videos and music.
PAGE_WINDOW_IDS = (PROGRAMS_WINDOW_ID, 10002, 10025, 10502)
# Actions that close the full screen interface.
CLOSE_ACTION_IDS = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)
# Folder of resources/skins with the interface. With more than one resolution Kodi would only look in the one closest to
# the screen, whatever the caller asks for.
SKIN = "Window"
SKIN_RESOLUTION = "1080i"
# Property of the interface, and property of the home window with the id of the open one.
INTERFACE_PROPERTY = "favmanager.interface"
WINDOW_ID_PROPERTY = "favmanager.interface_window_id"
SHOWN_TIMEOUT_MILLISECONDS = 5000
SHOWN_POLL_MILLISECONDS = 20
# Longest time that Kodi takes to show that it is opening something, and dialogs with which it shows it.
OPENING_SECONDS = 2.0
OPENING_CONDITION = "Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)"


class Opener:
    """Knows when Kodi was asked to open something: two openings together, as those of OK pressed twice, can make it exit."""

    def __init__(self) -> None:
        self._asked_at = float("-inf")

    def note(self) -> None:
        """Remember that something is being opened now."""
        self._asked_at = time.monotonic()

    def forget(self) -> None:
        """Accept another opening at once: the user has come back from what was opened."""
        self._asked_at = float("-inf")

    def is_opening(self) -> bool:
        """Tell whether Kodi may still be opening what was asked."""
        return time.monotonic() - self._asked_at < OPENING_SECONDS or bool(xbmc.getCondVisibility(OPENING_CONDITION))


def skin_file(file_name: str) -> tuple[str, str, str, str]:
    """Return the arguments with which Kodi builds a window of the interface.

    Args:
        file_name: Name of the XML file of the window.

    Returns:
        File name, addon folder, skin and resolution, for ``xbmcgui.WindowXML``.
    """
    return file_name, addon.install_dir(), SKIN, SKIN_RESOLUTION


def refresh_page() -> None:
    """Make Kodi read the shown page again."""
    xbmc.executebuiltin("Container.Refresh")


def open_page(window_id: int, url: str) -> None:
    """Show a page of the addon.

    Args:
        window_id: Id of the Kodi window that shows it.
        url: The URL of the page.
    """
    xbmc.executebuiltin(f'ActivateWindow({window_id},"{url}",return)')


def activate(window_id: int) -> None:
    """Bring a window to the foreground, and wait until Kodi has done it."""
    xbmc.executebuiltin(f"ActivateWindow({window_id})", True)


def page_window() -> int:
    """Return the id of the window that shows the pages now, that of the programs when it is another one."""
    current = xbmcgui.getCurrentWindowId()
    return current if current in PAGE_WINDOW_IDS else PROGRAMS_WINDOW_ID


def is_shown(url: str) -> bool:
    """Tell whether the user is looking at a page.

    Args:
        url: The URL of the page.
    """
    return xbmcgui.getCurrentWindowId() in PAGE_WINDOW_IDS and xbmc.getInfoLabel("Container.FolderPath").rstrip("/") == url.rstrip("/")


def wait_until_shown(url: str) -> bool:
    """Wait until Kodi shows a page that it has just received.

    A widget, another addon or a remote control reads the same page without showing it.

    Args:
        url: The URL of the page.

    Returns:
        False when the user did not open the page.
    """
    for _ in range(0, SHOWN_TIMEOUT_MILLISECONDS, SHOWN_POLL_MILLISECONDS):
        if xbmcgui.getCurrentWindowId() not in PAGE_WINDOW_IDS:
            return False
        if is_shown(url):
            return True
        xbmc.sleep(SHOWN_POLL_MILLISECONDS)
    return False


def row_property(list_id: int, name: str) -> str:
    """Return a property of the selected row of a list of the window on the screen, empty when there is none.

    It is never asked to the control: when Kodi loads the skin again it destroys the controls, and Python would use the
    address of one that no longer exists.

    Args:
        list_id: Id of the list.
        name: Name of the property.
    """
    return xbmc.getInfoLabel(f"Container({list_id}).ListItem.Property({name})")


def note_interface(window: xbmcgui.Window) -> None:
    """Remember the full screen interface, which must be the window on the screen."""
    window.setProperty(INTERFACE_PROPERTY, "true")
    if is_interface_shown():
        _home().setProperty(WINDOW_ID_PROPERTY, str(xbmcgui.getCurrentWindowId()))


def forget_interface() -> None:
    """Remember that the full screen interface was closed."""
    _home().clearProperty(WINDOW_ID_PROPERTY)


def is_interface_shown() -> bool:
    """Tell whether the window on the screen, under the dialogs, is the full screen interface."""
    return _is_interface(xbmcgui.getCurrentWindowId())


def show_open_interface() -> bool:
    """Bring the full screen interface back to the foreground.

    Returns:
        False when it is not open.
    """
    window_id = _home().getProperty(WINDOW_ID_PROPERTY)
    if not window_id or not _is_interface(int(window_id)):
        return False
    # Kodi forgets what is below when the user goes home: back from the interface then leads there.
    activate(HOME_WINDOW_ID)
    activate(int(window_id))
    return True


def _home() -> xbmcgui.Window:
    """Return the home window, whose properties are seen by every script of the addon."""
    return xbmcgui.Window(HOME_WINDOW_ID)


def _is_interface(window_id: int) -> bool:
    """Tell whether a window is the full screen interface: Kodi gives the id of a closed one to the next window."""
    try:
        return bool(xbmcgui.Window(window_id).getProperty(INTERFACE_PROPERTY))
    except RuntimeError:
        return False
