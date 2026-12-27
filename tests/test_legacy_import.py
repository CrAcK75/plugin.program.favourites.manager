"""Tests of the reading of the old data."""

from __future__ import annotations

from urllib.parse import quote, quote_plus

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.formats.legacy_import import LegacyTree, add_legacy_tree, read_legacy_tree
from resources.lib.favmanager.kodi.kodi_favourites import parse_favourites
from resources.lib.favmanager.model.item import ROOT_ID, Item, Kind, SortMode
from resources.lib.favmanager.model.library import Library

ROOT = "old"


class MemoryReader:
    """Old data held in a dictionary of paths and contents; folders are given separately."""

    def __init__(self, folders: list[str], files: dict[str, str]) -> None:
        self.folders = [ROOT, *(f"{ROOT}/{name}" for name in folders)]
        self.files = {f"{ROOT}/{path}": text.encode("utf-8") for path, text in files.items()}

    def list_folder(self, path: str) -> tuple[list[str], list[str]]:
        path = path.rstrip("/")
        if path not in self.folders:
            raise AddonError(ErrorCode.LEGACY_FOLDER_UNREADABLE, path)
        prefix = path + "/"

        def names(paths) -> list[str]:
            return [p[len(prefix) :] for p in paths if p.startswith(prefix) and "/" not in p[len(prefix) :]]

        return names(self.folders), names(self.files)

    def read_file(self, path: str) -> bytes:
        return self.files[path]

    def parse_favourites(self, data: bytes) -> list[tuple[str, str, str]]:
        return [(entry.name, entry.icon, entry.command) for entry in parse_favourites(data)]

    def normalise(self, path: str) -> str:
        return path.rstrip("/").casefold()


def xml(*entries: tuple[str, str]) -> str:
    """Build a ``favourites.xml``."""
    body = "".join(f'<favourite name="{name}">{command.replace("&", "&amp;")}</favourite>' for name, command in entries)
    return f"<favourites>{body}</favourites>"


def read(reader: MemoryReader, colours: dict[str, str] | None = None) -> LegacyTree:
    """Read the old data."""
    return read_legacy_tree(reader, ROOT, colours or {})


def by_name(tree: LegacyTree) -> dict[str, Item]:
    """Index the items by name."""
    return {item.name: item for item in tree.items}


def link(path: str) -> str:
    """Build the old command that opens a folder."""
    return (
        f'ActivateWindow(10001,"plugin://plugin.program.super.favourites/?mode=400&path={quote(path, safe="")}",return)'
    )


def test_tree_with_subfolders_keeps_order_and_positions() -> None:
    """Folders come before their content; only nested entries have positions."""
    reader = MemoryReader(
        ["b", "A", "A/sub"],
        {"favourites.xml": xml(("root film", "PlayMedia(x)")), "A/favourites.xml": xml(("one", "c1"), ("two", "c2"))},
    )

    tree = read(reader)

    assert [item.name for item in tree.items] == ["A", "b", "root film", "sub", "one", "two"]
    items = by_name(tree)
    assert items["A"].position == ""
    assert items["sub"].parent == items["A"].id
    assert items["sub"].position < items["one"].position < items["two"].position
    assert tree.count(Kind.FOLDER) == 3
    assert tree.count(Kind.FAVOURITE) == 3


def test_configuration_of_a_folder() -> None:
    """Values are read, ``none`` is ignored and values may contain ``=``."""
    reader = MemoryReader(
        ["full", "empty"],
        {
            "full/folder.cfg": "ICON=i.png\nFANART=f.jpg\nCOLOUR=Red\nDESC=a=b\nSORT=1\nLOCK=secret\n",
            "empty/folder.cfg": "ICON=None\nSORT=0\nCOLOUR=unknown",
        },
    )

    tree = read(reader, {"red": "ffff0000"})

    full, empty = by_name(tree)["full"], by_name(tree)["empty"]
    assert (full.icon, full.fanart, full.colour, full.description) == ("i.png", "f.jpg", "ffff0000", "a=b")
    assert full.sort is SortMode.NAME
    assert (empty.icon, empty.colour, empty.sort) == ("", "", SortMode.MANUAL)
    assert tree.locked == ["full"]


def test_hexadecimal_colour_is_kept() -> None:
    """A colour number needs no name."""
    reader = MemoryReader(["f"], {"f/folder.cfg": "COLOUR=FF00FF00"})

    assert read(reader).items[0].colour == "ff00ff00"


def test_favourite_options_and_old_prefix() -> None:
    """The options become fields and ``XBMC.`` is removed."""
    options = quote_plus("fanart=special://f.jpg&desc=hello")
    command = f'XBMC.PlayMedia("plugin://x/?a=1&sf_options={options}_options_sf")'
    reader = MemoryReader([], {"favourites.xml": xml(("a", command))})

    item = read(reader).items[0]

    assert item.command == 'PlayMedia("plugin://x/?a=1")'
    assert (item.fanart, item.description) == ("special://f.jpg", "hello")


def test_links_to_folders_are_converted_or_skipped() -> None:
    """Only links to imported folders survive."""
    search = 'ActivateWindow(10001,"plugin://plugin.program.super.favourites/?mode=0",return)'
    reader = MemoryReader(
        ["target"],
        {
            "favourites.xml": xml(
                ("to folder", link(f"{ROOT}/target")),
                ("to root", link(ROOT)),
                ("to missing", link(f"{ROOT}/gone")),
                ("to search", search),
            )
        },
    )

    tree = read(reader)

    items = by_name(tree)
    assert f"/folder/{items['target'].id}" in items["to folder"].command
    assert f"/folder/{ROOT_ID}" in items["to root"].command
    assert tree.skipped == ["to missing", "to search"]


def test_damaged_favourites_of_a_subfolder_are_skipped() -> None:
    """The rest is still imported."""
    reader = MemoryReader(["f"], {"f/favourites.xml": "<broken", "favourites.xml": xml(("a", "c"))})

    tree = read(reader)

    assert [item.name for item in tree.items] == ["f", "a"]
    assert tree.skipped == ["f/favourites.xml"]


def test_second_import_adds_nothing_and_ids_are_stable() -> None:
    """Reading twice gives the same ids."""
    reader = MemoryReader(["f"], {"f/favourites.xml": xml(("a", "c"))})
    library = Library()

    assert add_legacy_tree(library, read(reader)) == (1, 1)
    assert add_legacy_tree(library, read(reader)) == (0, 0)
    assert [item.id for item in read(reader).items] == [item.id for item in read(reader).items]
