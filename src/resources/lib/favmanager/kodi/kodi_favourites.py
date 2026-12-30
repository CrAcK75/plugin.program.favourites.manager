"""The favourites of Kodi: reading, and removal of one entry.

Kodi keeps its favourites in memory and writes ``favourites.xml`` again after every change, so the file is only read.
The JSON-RPC method ``Favourites.AddFavourite`` is a switch: it removes the favourite with the given target, whatever
its type, and adds one when there is none.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.formats import kodi_command
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.storage import atomic_file

FAVOURITES_FILE = "special://profile/favourites.xml"


@dataclass(frozen=True)
class KodiFavourite:
    """An entry of the Kodi favourites."""

    name: str
    command: str
    icon: str = ""


def parse_favourites(data: bytes) -> list[KodiFavourite]:
    """Read the content of a ``favourites.xml`` file.

    Args:
        data: The content of the file.

    Returns:
        The entries that have a name and a command.

    Raises:
        AddonError: If the content is not a list of favourites.
    """
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise AddonError(ErrorCode.KODI_FAVOURITES_UNREADABLE, str(error)) from error
    if root.tag != "favourites":
        raise AddonError(ErrorCode.KODI_FAVOURITES_UNREADABLE, f"unexpected element {root.tag}")
    return [KodiFavourite(entry.get("name", ""), entry.text.strip(), entry.get("thumb", "")) for entry in root.iter("favourite") if entry.get("name") and entry.text and entry.text.strip()]


def read_favourites() -> list[KodiFavourite]:
    """Return the favourites of the current Kodi profile, none when the file does not exist.

    Raises:
        AddonError: If the file cannot be read.
    """
    try:
        data = atomic_file.read_bytes(Path(addon.translate_path(FAVOURITES_FILE)))
    except FileNotFoundError:
        return []
    except OSError as error:
        raise AddonError(ErrorCode.KODI_FAVOURITES_UNREADABLE, str(error)) from error
    return parse_favourites(data)


def find_favourite(command: str) -> KodiFavourite:
    """Return the entry with a command.

    Args:
        command: The command of the entry.

    Raises:
        AddonError: If the entry no longer exists.
    """
    for entry in read_favourites():
        if entry.command == command:
            return entry
    # The command can contain credentials, and the detail goes to the log.
    raise AddonError(ErrorCode.ITEM_NOT_FOUND, "Kodi favourite")


def remove_favourite(command: str) -> bool:
    """Remove an entry from the Kodi favourites.

    Args:
        command: The command of the entry.

    Returns:
        False when the entry is still there, because Kodi cannot tell it from another one with the same target.
    """
    target = kodi_command.command_target(command)
    before = read_favourites()
    same_target = [entry for entry in before if kodi_command.command_target(entry.command) == target]
    if not target or len(same_target) != 1:
        return False
    _switch(same_target[0].name, target)
    after = read_favourites()
    if len(after) > len(before):
        # Kodi did not find the entry and added a new one: take it away again.
        _switch(same_target[0].name, target)
        return False
    return all(entry.command != command for entry in after)


def _switch(title: str, path: str) -> None:
    """Remove the favourite with a target, or add it when there is none.

    Args:
        title: Name of the favourite.
        path: Its target.
    """
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "Favourites.AddFavourite",
        "params": {"title": title, "type": "media", "path": path},
    }
    xbmc.executeJSONRPC(json.dumps(request))
