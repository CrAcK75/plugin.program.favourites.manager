"""Kodi dialogs of the addon. No other module uses ``xbmcgui.Dialog``."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator, Sequence

import xbmcgui

from resources.lib.favmanager.kodi import addon

# Value of the "type" parameter of xbmcgui.Dialog().browseSingle().
BROWSE_IMAGE = 2


def notify(text: str, error: bool = False) -> None:
    """Show a short notification.

    Args:
        text: The message.
        error: True to show the error icon.
    """
    icon = xbmcgui.NOTIFICATION_ERROR if error else xbmcgui.NOTIFICATION_INFO
    xbmcgui.Dialog().notification(addon.ADDON_NAME, text, icon)


def tell(text: str) -> None:
    """Show a message in a window that stays open until the user closes it.

    Args:
        text: The message.
    """
    xbmcgui.Dialog().ok(addon.ADDON_NAME, text)


@contextlib.contextmanager
def working(text: str) -> Iterator[None]:
    """Show that a long operation is running, for the duration of the ``with`` block.

    Args:
        text: What is running.
    """
    progress = xbmcgui.DialogProgressBG()
    progress.create(addon.ADDON_NAME, text)
    try:
        yield
    finally:
        progress.close()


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


def context_menu(labels: Sequence[str]) -> int:
    """Show some commands as Kodi shows its context menu.

    Args:
        labels: The commands.

    Returns:
        The index of the chosen command, -1 when cancelled.
    """
    return xbmcgui.Dialog().contextmenu(list(labels))


def choose_many(heading: str, labels: Sequence[str], selected: Sequence[int] = ()) -> list[int] | None:
    """Ask to tick some entries of a list.

    Args:
        heading: Title of the list.
        labels: The entries.
        selected: Indexes of the entries already ticked.

    Returns:
        The indexes of the ticked entries in ascending order, None when cancelled.
    """
    result = xbmcgui.Dialog().multiselect(heading, list(labels), preselect=list(selected))
    return None if result is None else sorted(result)


def choose_image(heading: str) -> str:
    """Ask to choose an image file.

    Args:
        heading: Title of the window.

    Returns:
        The path of the image, empty when cancelled.
    """
    return xbmcgui.Dialog().browseSingle(BROWSE_IMAGE, heading, "files", useThumbs=True)


def choose_colour(heading: str, current: str = "") -> str:
    """Ask to choose a colour.

    Args:
        heading: Title of the window.
        current: Current colour as ARGB hexadecimal, empty for none.

    Returns:
        The colour as eight lowercase hexadecimal digits (ARGB), empty when cancelled.
    """
    return xbmcgui.Dialog().colorpicker(heading, current).lower()
