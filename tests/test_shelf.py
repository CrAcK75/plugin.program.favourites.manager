"""Tests of what the full screen interface shows."""

from __future__ import annotations

import itertools

import pytest

from resources.lib.favmanager.model.item import ROOT_ID, Item, Kind, SortMode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.window.shelf import Place, Row, Shelf

COMMANDS = [Row(Place.NEW_FOLDER), Row(Place.KODI), Row(Place.TRASH)]


def make_library(*items: tuple[str, str, bool]) -> Library:
    """Build a library from (id, parent, is folder); the id is also the name."""
    positions = itertools.count(1)
    return Library([Item(key, Kind.FOLDER if is_folder else Kind.FAVOURITE, parent, f"{next(positions):03}", key) for key, parent, is_folder in items], clock=lambda: 1)


@pytest.fixture
def library() -> Library:
    """Two sections: the first has favourites only in its subfolders, the second one in itself."""
    return make_library(
        ("tv", ROOT_ID, True),
        ("films", "tv", True),
        ("old", "films", True),
        ("series", "tv", True),
        ("music", ROOT_ID, True),
        ("film 1", "films", False),
        ("Fílm 2", "films", False),
        ("film 0", "old", False),
        ("song", "music", False),
    )


def folders(shelf: Shelf) -> list[tuple[str, int, int, bool | None]]:
    """Return the rows of the folders below the main one."""
    return [(row.folder_id, row.level, row.count, row.is_open) for row in shelf.rows() if row.place is Place.FOLDER][1:]


def names(shelf: Shelf) -> list[str]:
    """Return the names of the favourites shown."""
    return [item.name for item in shelf.favourites()]


def test_first_folder_with_favourites_is_shown(library: Library) -> None:
    """The user finds something at once, with the folders that contain it open."""
    shelf = Shelf(library)

    assert (shelf.place, shelf.folder_id, names(shelf)) == (Place.FOLDER, "films", ["film 1", "Fílm 2"])
    assert folders(shelf) == [("tv", 0, 3, True), ("films", 1, 3, False), ("series", 1, 0, None), ("music", 0, 1, None)]


def test_empty_library_shows_the_main_folder_and_the_commands() -> None:
    """The rows never depend on the content."""
    shelf = Shelf(Library())

    assert shelf.folder_id == ROOT_ID
    assert shelf.rows() == [Row(Place.FOLDER, ROOT_ID), *COMMANDS]


def test_main_folder_counts_only_its_own_favourites(library: Library) -> None:
    """The others are counted by the folders written below it."""
    library.add_favourite(ROOT_ID, "free", "cmd")

    shelf = Shelf(library)

    assert shelf.folder_id == ROOT_ID
    assert shelf.rows()[0] == Row(Place.FOLDER, ROOT_ID, count=1)


def test_toggle_opens_and_closes_a_folder(library: Library) -> None:
    """The subfolders are written, shifted, just below it."""
    shelf = Shelf(library)

    shelf.toggle("films")
    opened = folders(shelf)
    shelf.toggle("tv")

    assert opened[1:3] == [("films", 1, 3, True), ("old", 2, 1, None)]
    assert folders(shelf) == [("tv", 0, 3, False), ("music", 0, 1, None)]


def test_show_tells_whether_something_changed(library: Library) -> None:
    """The command that creates a folder keeps the last one, where the new folder goes."""
    shelf = Shelf(library)

    assert not shelf.show(Row(Place.FOLDER, "films"))
    assert not shelf.show(Row(Place.NEW_FOLDER))
    assert shelf.show(Row(Place.TRASH))
    assert (shelf.place, names(shelf)) == (Place.TRASH, [])
    assert shelf.show(Row(Place.NEW_FOLDER))
    assert (shelf.place, shelf.folder_id) == (Place.FOLDER, "films")


def test_hidden_and_deleted_items_are_not_shown(library: Library) -> None:
    """Neither those below them; the trash counts what the user deleted."""
    library.update("films", hidden=True)
    library.delete("song")

    shelf = Shelf(library)

    assert (shelf.folder_id, names(shelf)) == (ROOT_ID, [])
    assert folders(shelf) == [("tv", 0, 0, False), ("music", 0, 0, None)]
    assert shelf.rows()[-1] == Row(Place.TRASH, count=1)


def test_search_ignores_accents_and_case_and_sorts_by_name(library: Library) -> None:
    """Every shown folder is searched."""
    library.update("old", hidden=True)
    shelf = Shelf(library)

    shelf.search("FILM")
    found = names(shelf)
    shelf.end_search()

    assert found == ["film 1", "Fílm 2"]
    assert (shelf.place, shelf.folder_id) == (Place.FOLDER, "films")


def test_favourites_follow_the_order_of_the_folder(library: Library) -> None:
    """The same of the classic page."""
    library.add_favourite("films", "a film", "cmd")
    library.update("films", sort=SortMode.NAME)

    assert names(Shelf(library)) == ["a film", "film 1", "Fílm 2"]


@pytest.mark.parametrize(("deleted", "expected"), [("films", "tv"), ("tv", ROOT_ID), ("music", "films")])
def test_replace_shows_the_nearest_folder_still_there(library: Library, deleted: str, expected: str) -> None:
    """Another device or a command may have deleted the folder shown."""
    shelf = Shelf(library)
    newer = Library(library.items(), clock=lambda: 2)
    newer.delete(deleted)

    shelf.replace(newer)

    assert shelf.folder_id == expected


def test_replace_opens_the_folders_above_the_one_shown(library: Library) -> None:
    """A folder moved into a closed one keeps its row."""
    shelf = Shelf(library)
    newer = Library(library.items(), clock=lambda: 2)
    newer.move("films", "music")

    shelf.replace(newer)

    assert ("films", 1, 3, False) in folders(shelf)
    assert [item.name for item in shelf.path("films")] == ["music", "films"]
