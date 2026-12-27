"""Import of the data of Super Favourites. The old files are only read."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import replace

import xbmcvfs

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import manage
from resources.lib.favmanager.formats.legacy_command import LEGACY_ADDON_ID
from resources.lib.favmanager.formats.legacy_import import LegacyTree, add_legacy_tree, read_legacy_tree
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.images import stored_image
from resources.lib.favmanager.kodi.kodi_favourites import parse_favourites
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import Item, Kind

DEFAULT_ROOT = f"special://profile/addon_data/{LEGACY_ADDON_ID}/Super Favourites/"
COLOURS_FILE = "special://xbmc/system/colors.xml"


class VfsReader:
    """Access to the old files through Kodi."""

    def list_folder(self, path: str) -> tuple[list[str], list[str]]:
        """Return the names of the subfolders and of the files of a folder.

        Raises:
            AddonError: ``LEGACY_FOLDER_UNREADABLE`` if the folder does not exist.
        """
        folder = path.rstrip("/\\") + "/"
        if not xbmcvfs.exists(folder):
            raise AddonError(ErrorCode.LEGACY_FOLDER_UNREADABLE, path)
        folders, files = xbmcvfs.listdir(folder)
        return folders, files

    def read_file(self, path: str) -> bytes:
        """Return the content of a file."""
        return _read(path)

    def parse_favourites(self, data: bytes) -> list[tuple[str, str, str]]:
        """Return (name, icon, command) of every entry of a ``favourites.xml``."""
        return [(entry.name, entry.icon, entry.command) for entry in parse_favourites(data)]

    def normalise(self, path: str) -> str:
        """Return the same text for every way of writing the path of a folder."""
        if not path:
            return ""
        return addon.translate_path(path).replace("\\", "/").rstrip("/").casefold()


def read_colours() -> dict[str, str]:
    """Return the ARGB values of the colour names of Kodi, empty when the file cannot be read."""
    try:
        root = ET.fromstring(_read(COLOURS_FILE))
    except ET.ParseError:
        return {}
    return {element.get("name", "").lower(): (element.text or "").strip().lower() for element in root.iter("color")}


def import_legacy(request: Request) -> None:
    """Ask for the old data and add it to the library.

    Args:
        request: The request.
    """
    root = _ask_root()
    if not root:
        return
    tree = read_legacy_tree(VfsReader(), root, read_colours())
    if not tree.items:
        dialogs.notify(addon.get_string(strings.NOTHING_FOUND))
        return
    if not _confirmed(tree):
        return
    tree.items = [_with_stored_images(item) for item in tree.items]
    with library_store().edit() as library:
        folders, favourites = add_legacy_tree(library, tree)
    dialogs.notify(addon.get_string(strings.IMPORT_DONE).format(folders, favourites))
    if tree.skipped:
        dialogs.show_text(addon.get_string(strings.NOT_IMPORTED), "\n".join(tree.skipped))
    addon.log("Imported %s folders and %s favourites, %s not imported", folders, favourites, len(tree.skipped))
    manage.refresh()


def _read(path: str) -> bytes:
    """Return the content of a file read through Kodi."""
    with xbmcvfs.File(path) as stream:
        return bytes(stream.readBytes())


def _ask_root() -> str:
    """Ask where the old data is, empty when cancelled."""
    if xbmcvfs.exists(DEFAULT_ROOT):
        labels = [addon.get_string(strings.DEFAULT_LOCATION), addon.get_string(strings.OTHER_LOCATION)]
        index = dialogs.choose(addon.get_string(strings.IMPORT_LEGACY), labels)
        if index < 0:
            return ""
        if index == 0:
            return DEFAULT_ROOT
    return dialogs.choose_directory(addon.get_string(strings.CHOOSE_LEGACY_FOLDER))


def _confirmed(tree: LegacyTree) -> bool:
    """Ask to confirm the import, and also the loss of the passwords."""
    question = addon.get_string(strings.CONFIRM_IMPORT).format(tree.count(Kind.FOLDER), tree.count(Kind.FAVOURITE))
    if not dialogs.confirm(question):
        return False
    if not tree.locked:
        return True
    return dialogs.confirm(addon.get_string(strings.CONFIRM_LOCKED).format(len(tree.locked)))


def _with_stored_images(item: Item) -> Item:
    """Copy into the store the images that live in the data of the old addon."""
    return replace(item, icon=_stored(item.icon), fanart=_stored(item.fanart))


def _stored(path: str) -> str:
    """Return the value to save for an image of the old data, empty when it cannot be read."""
    if LEGACY_ADDON_ID not in path:
        return path
    try:
        return stored_image(path)
    except AddonError:
        return ""
