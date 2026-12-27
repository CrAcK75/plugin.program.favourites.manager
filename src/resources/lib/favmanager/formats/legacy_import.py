"""Reading of the data of Super Favourites: every folder on the disk is a folder of the library.

The ids depend only on the path and on the command, so a second import, also on another device, finds the same items.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Protocol

from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.formats import kodi_command
from resources.lib.favmanager.formats.legacy_command import (
    legacy_folder_path,
    parse_legacy_command,
    points_to_legacy_addon,
)
from resources.lib.favmanager.model.item import ROOT_ID, Item, Kind, SortMode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.position import spread_keys

ADDON_URL = "plugin://plugin.program.favourites.manager"
PROGRAMS_WINDOW = 10001
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, f"{ADDON_URL}/import")
FAVOURITES_FILE = "favourites.xml"
CONFIG_FILE = "folder.cfg"
SORT_BY_NAME = "1"
COLOUR_PATTERN = re.compile(r"[0-9a-f]{8}")
OLD_PREFIX_PATTERN = re.compile(r"^xbmc\.", re.IGNORECASE)


class LegacyReader(Protocol):
    """Access to the old files, given by the layer that knows Kodi."""

    def list_folder(self, path: str) -> tuple[list[str], list[str]]:
        """Return the names of the subfolders and of the files; raise ``AddonError`` when it cannot be read."""
        ...

    def read_file(self, path: str) -> bytes:
        """Return the content of a file."""
        ...

    def parse_favourites(self, data: bytes) -> list[tuple[str, str, str]]:
        """Return (name, icon, command) of every entry; raise ``AddonError`` when the file is damaged."""
        ...

    def normalise(self, path: str) -> str:
        """Return the same text for every way of writing the path of a folder."""
        ...


@dataclass
class LegacyTree:
    """What was found: the items, the folders with a password and the entries that cannot be imported."""

    items: list[Item] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def count(self, kind: Kind) -> int:
        """Return the number of items of a kind."""
        return sum(item.kind is kind for item in self.items)


def read_legacy_tree(reader: LegacyReader, root: str, colours: Mapping[str, str]) -> LegacyTree:
    """Read the old folders and favourites.

    Args:
        reader: Access to the files.
        root: The main folder of the old data.
        colours: ARGB values of the colour names of Kodi, with lowercase names.

    Returns:
        The items, with every folder before its content.

    Raises:
        AddonError: If the main folder cannot be read.
    """
    return _TreeReader(reader, colours).read(root)


def add_legacy_tree(library: Library, tree: LegacyTree) -> tuple[int, int]:
    """Add the items that are not in the library yet.

    Args:
        library: The library to change.
        tree: The items read from the old data.

    Returns:
        The numbers of added folders and favourites.
    """
    added = [library.add(item) for item in tree.items if not library.contains(item.id)]
    folders = sum(item.is_folder for item in added)
    return folders, len(added) - folders


def _join(folder: str, name: str) -> str:
    """Return the path of an entry of a folder."""
    return folder.rstrip("/\\") + "/" + name


def _parse_config(data: bytes) -> dict[str, str]:
    """Read the ``KEY=value`` lines of ``folder.cfg``; the value ``none`` means no value."""
    config = {}
    for line in data.decode("utf-8-sig", errors="replace").splitlines():
        key, separator, value = line.partition("=")
        value = value.strip()
        if separator and value.lower() != "none":
            config[key.strip().upper()] = value
    return config


class _TreeReader:
    """One visit of the old folders."""

    def __init__(self, reader: LegacyReader, colours: Mapping[str, str]) -> None:
        self._reader = reader
        self._colours = colours
        self._tree = LegacyTree()
        self._folder_ids: dict[str, str] = {}
        self._names: dict[str, str] = {}

    def read(self, root: str) -> LegacyTree:
        """Visit the main folder, then convert the links between the old folders."""
        self._folder_ids[self._reader.normalise(root)] = ROOT_ID
        self._read_content(root, "", ROOT_ID, self._reader.list_folder(root))
        self._convert_links()
        return self._tree

    def _read_content(self, path: str, relative: str, folder_id: str, content: tuple[list[str], list[str]]) -> None:
        """Read the favourites and the subfolders of a folder."""
        folders, files = content
        entries: list[Item] = []
        subfolders: list[tuple[str, str, str, tuple[list[str], list[str]]]] = []
        for name in sorted(folders, key=str.casefold):
            child_path, child_relative = _join(path, name), f"{relative}/{name}".lstrip("/")
            try:
                child_content = self._reader.list_folder(child_path)
            except AddonError:
                self._tree.skipped.append(child_relative)
                continue
            folder = self._read_folder(child_path, child_relative, folder_id, name, child_content[1])
            entries.append(folder)
            subfolders.append((child_path, child_relative, folder.id, child_content))
        if FAVOURITES_FILE in files:
            entries += self._read_favourites(_join(path, FAVOURITES_FILE), relative, folder_id)
        # The entries of the main folder have no position: the library places them after the existing ones.
        positions = [""] * len(entries) if folder_id == ROOT_ID else spread_keys(len(entries))
        self._tree.items += [replace(entry, position=key) for entry, key in zip(entries, positions)]
        for subfolder in subfolders:
            self._read_content(*subfolder)

    def _read_folder(self, path: str, relative: str, parent: str, name: str, files: list[str]) -> Item:
        """Create the item of a folder from its configuration."""
        config = _parse_config(self._reader.read_file(_join(path, CONFIG_FILE))) if CONFIG_FILE in files else {}
        if config.get("LOCK"):
            self._tree.locked.append(relative)
        folder_id = str(uuid.uuid5(NAMESPACE, f"folder:{relative}"))
        self._folder_ids[self._reader.normalise(path)] = folder_id
        return Item(
            folder_id,
            Kind.FOLDER,
            parent,
            name=name,
            icon=config.get("ICON", ""),
            fanart=config.get("FANART", ""),
            colour=self._colour(config.get("COLOUR", "")),
            description=config.get("DESC", ""),
            sort=SortMode.NAME if config.get("SORT") == SORT_BY_NAME else SortMode.MANUAL,
        )

    def _read_favourites(self, path: str, relative: str, folder_id: str) -> list[Item]:
        """Create the items of the favourites of a folder."""
        try:
            entries = self._reader.parse_favourites(self._reader.read_file(path))
        except AddonError:
            self._tree.skipped.append(f"{relative}/{FAVOURITES_FILE}".lstrip("/"))
            return []
        items: dict[str, Item] = {}
        for name, icon, old_command in entries:
            parsed = parse_legacy_command(old_command)
            command = OLD_PREFIX_PATTERN.sub("", parsed.command.strip())
            item_id = str(uuid.uuid5(NAMESPACE, f"favourite:{relative}\n{command}"))
            item = Item(
                item_id,
                Kind.FAVOURITE,
                folder_id,
                name=name,
                command=command,
                icon=icon,
                fanart=parsed.fanart,
                description=parsed.description,
            )
            items.setdefault(item_id, item)
            self._names[item_id] = f"{relative}/{name}".lstrip("/")
        return list(items.values())

    def _colour(self, value: str) -> str:
        """Return the ARGB value of a colour name or number, empty when unknown."""
        colour = value.lower()
        return colour if COLOUR_PATTERN.fullmatch(colour) else self._colours.get(colour, "")

    def _convert_links(self) -> None:
        """Point the links between the old folders to the new ones and leave out what needs the old addon."""
        kept = []
        for item in self._tree.items:
            if not points_to_legacy_addon(item.command):
                kept.append(item)
                continue
            path = legacy_folder_path(item.command)
            folder_id = self._folder_ids.get(self._reader.normalise(path)) if path else None
            if folder_id is None:
                self._tree.skipped.append(self._names[item.id])
                continue
            url = kodi_command.quote(f"{ADDON_URL}/folder/{folder_id}")
            kept.append(replace(item, command=f"ActivateWindow({PROGRAMS_WINDOW},{url},return)"))
        self._tree.items = kept
