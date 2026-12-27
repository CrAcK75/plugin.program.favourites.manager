"""Addition of any Kodi item to the library."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import unquote

import xbmcgui

from resources.lib.favmanager.features.folder_picker import choose_folder, choose_in_section
from resources.lib.favmanager.features.sections import section_look
from resources.lib.favmanager.formats import kodi_command
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.section import section_id

PICTURE_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff")
MEDIA_WINDOWS = frozenset({10001, 10002, 10025, 10040, 10502, 10821, *range(10700, 10712)})
VIDEO_WINDOW = 10025
WINDOWS_BY_PREFIX = (("musicdb://", 10502), ("library://music", 10502), ("addons://", 10040), ("picturedb://", 10002))


@dataclass(frozen=True)
class Candidate:
    """A Kodi item that can become a favourite."""

    name: str
    command: str
    icon: str = ""
    fanart: str = ""


def candidate_from_item(item: xbmcgui.ListItem, window_id: int) -> Candidate | None:
    """Turn a list item into a candidate favourite.

    Args:
        item: The chosen item.
        window_id: Id of the window that shows it.

    Returns:
        The candidate, or None when the item cannot be added.
    """
    command = _command(item, window_id)
    if command is None:
        return None
    name = item.getLabel().strip() or kodi_command.command_target(command)
    icons = (_art(item, key) for key in ("thumb", "icon", "poster"))
    return Candidate(name, command, next((icon for icon in icons if icon), ""), _art(item, "fanart"))


def add_candidate(candidate: Candidate) -> bool:
    """Add a candidate to the section of its addon, or to a chosen folder when it does not come from an addon.

    Args:
        candidate: The favourite to add.

    Returns:
        False when cancelled, True when it is in the folder.
    """
    store = library_store()
    origin = kodi_command.command_addon(candidate.command)
    section = section_id(origin) if origin and origin != addon.ADDON_ID else ""
    folder_id = choose_in_section(store, section) if section else choose_folder(store)
    if not folder_id:
        return False
    is_new_section = folder_id == section and not store.load().contains(section)
    name, icon = section_look(origin) if is_new_section else ("", "")
    with store.edit() as library:
        folder = library.ensure_section(section, name, icon) if folder_id == section else library.get(folder_id)
        present = library.find_command(folder_id, candidate.command)
        if present is None:
            library.add_favourite(folder_id, candidate.name, candidate.command, candidate.icon, candidate.fanart)
        else:
            library.update(present.id, hidden=False)
    name = addon.ADDON_NAME if folder_id == ROOT_ID else folder.name
    message = strings.ADDED_TO if present is None or present.hidden else strings.ALREADY_IN_FOLDER
    dialogs.notify(addon.get_string(message).format(name))
    return True


def add_from_context(item: xbmcgui.ListItem, window_id: int) -> None:
    """Add the item of the context menu.

    Args:
        item: The chosen item.
        window_id: Id of the window that shows it.
    """
    candidate = candidate_from_item(item, window_id)
    if candidate is None:
        dialogs.notify(addon.get_string(strings.CANNOT_BE_ADDED), error=True)
        return
    add_candidate(candidate)


def _command(item: xbmcgui.ListItem, window_id: int) -> str | None:  # noqa: PLR0911 - one return per rule
    """Return the built-in command that opens an item, or None."""
    path = item.getPath()
    if not path:
        return None
    if path.startswith(kodi_command.FAVOURITES_PROTOCOL):
        return kodi_command.decode_favourites_url(path)
    if item.isFolder():
        return f"ActivateWindow({_window(path, window_id)},{kodi_command.quote(path)},return)"
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if path.startswith("script://"):
        return f"RunScript({kodi_command.quote(path[len('script://') :].rstrip('/'))})"
    if path.startswith("addons://"):
        return f"RunAddon({kodi_command.quote(last)})" if "." in last else None
    if path.startswith("androidapp://"):
        return f"StartAndroidActivity({kodi_command.quote(last)})"
    if path.startswith("videodb://"):
        return _play(item.getVideoInfoTag().getFilenameAndPath() or path)
    if path.startswith("musicdb://"):
        return _play(item.getMusicInfoTag().getURL() or path)
    if path.lower().endswith(PICTURE_SUFFIXES):
        return f"ShowPicture({kodi_command.quote(path)})"
    return _play(path)


def _play(path: str) -> str:
    """Return the command that plays a path."""
    return f"PlayMedia({kodi_command.quote(path)})"


def _window(path: str, window_id: int) -> int:
    """Return the window that can show a folder."""
    if window_id in MEDIA_WINDOWS:
        return window_id
    return next((window for prefix, window in WINDOWS_BY_PREFIX if path.startswith(prefix)), VIDEO_WINDOW)


def _art(item: xbmcgui.ListItem, key: str) -> str:
    """Return an image of an item without the ``image://`` wrapper, empty when it cannot be reused."""
    value = item.getArt(key)
    if not value.startswith("image://"):
        return value
    inner = unquote(value[len("image://") :].rstrip("/"))
    scheme, separator, _ = inner.partition("://")
    return "" if separator and "@" in scheme else inner
