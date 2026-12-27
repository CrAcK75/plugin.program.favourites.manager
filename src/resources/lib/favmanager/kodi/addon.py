"""Identity of the addon and access to its strings, settings, folders and log.

No other module uses ``xbmcaddon``, reads a setting or writes to the Kodi log.
"""

from __future__ import annotations

from pathlib import Path

import xbmc
import xbmcaddon
import xbmcvfs

ADDON_ID = "plugin.program.favourites.manager"
ADDON_NAME = "Favourites Manager"
BASE_URL = f"plugin://{ADDON_ID}"
PROFILE_URL = f"special://profile/addon_data/{ADDON_ID}/"


def get_string(string_id: int) -> str:
    """Return a localized string.

    Args:
        string_id: One of the ids of ``kodi/strings.py``.

    Returns:
        The text in the language of Kodi.
    """
    return xbmcaddon.Addon(ADDON_ID).getLocalizedString(string_id)


def translate_path(path: str) -> str:
    """Return the path on the device of a ``special://`` path; any other path is returned unchanged.

    Args:
        path: The Kodi path.

    Returns:
        The path on the device.
    """
    return xbmcvfs.translatePath(path)


def profile_dir() -> Path:
    """Return the data folder of the addon, created when missing."""
    folder = Path(translate_path(PROFILE_URL))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def show_commands() -> bool:
    """Tell whether the commands (new folder, Kodi favourites, settings) are shown at the end of the lists."""
    return xbmcaddon.Addon(ADDON_ID).getSettings().getBool("show_commands")


def open_settings() -> None:
    """Open the settings window of the addon."""
    xbmcaddon.Addon(ADDON_ID).openSettings()


def log(message: str, *args: object, level: int = xbmc.LOGINFO) -> None:
    """Write a line to the Kodi log.

    Args:
        message: Text with ``%s`` placeholders.
        args: Values of the placeholders.
        level: One of the ``xbmc.LOG*`` levels.
    """
    xbmc.log(f"[{ADDON_ID}] {message % args if args else message}", level)
