"""Kodi dialogs of the addon. No other module uses ``xbmcgui.Dialog``."""

from __future__ import annotations

from collections.abc import Sequence

import xbmcgui

from resources.lib.favmanager.kodi import addon

# Values of the "type" parameter of xbmcgui.Dialog().browseSingle().
BROWSE_FOLDER = 0
BROWSE_IMAGE = 2


def notify(text: str, error: bool = False) -> None:
    """Show a short notification.

    Args:
        text: The message.
        error: True to show the error icon.
    """
    icon = xbmcgui.NOTIFICATION_ERROR if error else xbmcgui.NOTIFICATION_INFO
    xbmcgui.Dialog().notification(addon.ADDON_NAME, text, icon)


def confirm(text: str) -> bool:
    """Ask a yes/no question.

    Args:
        text: The question.

    Returns:
        True when the user answers yes.
    """
    return xbmcgui.Dialog().yesno(addon.ADDON_NAME, text)


def ask_text(heading: str, current: str = "") -> str:
    """Ask for a text.

    Args:
        heading: Title of the keyboard.
        current: Text to edit.

    Returns:
        The text without spaces around it, empty when cancelled.
    """
    return xbmcgui.Dialog().input(heading, current).strip()


def choose(heading: str, labels: Sequence[str], selected: int = -1) -> int:
    """Ask to choose an entry of a list.

    Args:
        heading: Title of the list.
        labels: The entries.
        selected: Index of the current entry, -1 for none.

    Returns:
        The index of the chosen entry, -1 when cancelled.
    """
    return xbmcgui.Dialog().select(heading, list(labels), preselect=selected)


def show_text(heading: str, text: str) -> None:
    """Show a long text.

    Args:
        heading: Title of the window.
        text: The text.
    """
    xbmcgui.Dialog().textviewer(heading, text)


def choose_image(heading: str) -> str:
    """Ask to choose an image file.

    Args:
        heading: Title of the window.

    Returns:
        The path of the image, empty when cancelled.
    """
    return xbmcgui.Dialog().browseSingle(BROWSE_IMAGE, heading, "files", useThumbs=True)


def choose_directory(heading: str) -> str:
    """Ask to choose a folder of the device or of the network.

    Args:
        heading: Title of the window.

    Returns:
        The path of the folder, empty when cancelled.
    """
    return xbmcgui.Dialog().browseSingle(BROWSE_FOLDER, heading, "files")


def choose_colour(heading: str, current: str = "") -> str:
    """Ask to choose a colour.

    Args:
        heading: Title of the window.
        current: Current colour as ARGB hexadecimal, empty for none.

    Returns:
        The colour as eight lowercase hexadecimal digits (ARGB), empty when cancelled.
    """
    return xbmcgui.Dialog().colorpicker(heading, current).lower()
