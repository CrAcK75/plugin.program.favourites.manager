"""Opening of the favourites."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import xbmc
import xbmcgui
import xbmcplugin

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.formats.kodi_command import command_target, split_command
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import NO_HANDLE, Request

PLAYLIST_SUFFIXES = (".m3u", ".pls", ".xsp", ".strm")
ADDON_ID_PATTERN = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)+", re.IGNORECASE)
ADDON_COMMANDS = ("runaddon", "runscript")


def open_favourite(request: Request, item_id: str) -> None:
    """Run the command of a favourite.

    Args:
        request: The request.
        item_id: Id of the favourite.

    Raises:
        AddonError: ``ITEM_NOT_FOUND`` if the id is unknown or is a folder.
    """
    item = library_store().load().get(item_id)
    if item.is_folder:
        raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id)
    open_command(request, item.command)


def open_command(request: Request, command: str) -> None:
    """Run a command, answering to Kodi when it expects a resolved item.

    Args:
        request: The request.
        command: The built-in command.
    """
    missing = missing_addon(command)
    path = _playable_path(command)
    if request.handle != NO_HANDLE:
        if path and not missing:
            xbmcplugin.setResolvedUrl(request.handle, True, xbmcgui.ListItem(path=path))
            return
        xbmcplugin.setResolvedUrl(request.handle, False, xbmcgui.ListItem())
    if missing:
        dialogs.notify(addon.get_string(strings.ADDON_MISSING).format(missing), error=True)
        return
    xbmc.executebuiltin(command)


def missing_addon(command: str) -> str:
    """Return the id of the addon that a command needs and is not installed, or an empty text."""
    name = split_command(command)[0].lower()
    target = command_target(command)
    addon_id = ""
    if target.startswith("plugin://"):
        addon_id = urlsplit(target).netloc
    elif name in ADDON_COMMANDS and ADDON_ID_PATTERN.fullmatch(target) and not target.endswith(".py"):
        addon_id = target
    if addon_id and not xbmc.getCondVisibility(f"System.HasAddon({addon_id})"):
        return addon_id
    return ""


def _playable_path(command: str) -> str:
    """Return the path that Kodi can play directly, empty for the other commands."""
    name, parameters = split_command(command)
    if name.lower() != "playmedia" or len(parameters) != 1:
        return ""
    path = parameters[0]
    if path.endswith("/") or path.lower().endswith(PLAYLIST_SUFFIXES):
        return ""
    return path
