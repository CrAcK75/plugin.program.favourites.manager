"""Tests of the management commands."""

from __future__ import annotations

from typing import Callable

import pytest

from conftest import FakeKodi
from resources.lib.favmanager.features import manage
from resources.lib.favmanager.features.folder_picker import choose_folder
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID, ContentMode, SortMode

REFRESH = ["Container.Refresh"]
REQUEST = Request("/x")


@pytest.fixture
def ids(kodi: FakeKodi) -> dict[str, str]:
    """Create a folder with a subfolder, then two favourites in the root."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "folder")
        sub = library.add_folder(folder.id, "sub")
        first = library.add_favourite(ROOT_ID, "first", "one")
        second = library.add_favourite(ROOT_ID, "second", "two")
    return {"folder": folder.id, "sub": sub.id, "first": first.id, "second": second.id}


def names(folder_id: str = ROOT_ID) -> list[str]:
    """Return the names of the content of a folder."""
    return [item.name for item in library_store().load().children(folder_id)]


def test_new_folder_and_rename_save_and_refresh(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The typed names are stored."""
    kodi.texts.extend(["created", "renamed"])

    manage.new_folder(REQUEST, ids["folder"])
    manage.rename(REQUEST, ids["first"])

    assert names(ids["folder"]) == ["sub", "created"]
    assert names() == ["folder", "renamed", "second"]
    assert kodi.builtins == REFRESH * 2


def test_move_of_a_folder_does_not_offer_itself_nor_its_subfolders(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """Only the root and new folder are offered."""
    kodi.choices.append(-1)

    manage.move(REQUEST, ids["folder"])

    assert kodi.shown_choices == [["Favourites Manager", "New folder..."]]
    assert kodi.builtins == []


def test_move_and_copy_to_a_chosen_folder(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The labels show the path of the folders."""
    kodi.choices.extend([2, 1])

    manage.move(REQUEST, ids["first"])
    manage.copy(REQUEST, ids["second"])

    assert kodi.shown_choices[0] == ["Favourites Manager", "folder", "folder / sub", "New folder..."]
    assert names(ids["sub"]) == ["first"]
    assert names(ids["folder"]) == ["sub", "second"]
    assert kodi.builtins == REFRESH * 2


def test_choose_folder_can_create_a_new_folder(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The name is asked first, then where to put it."""
    kodi.choices.extend([3, 1])
    kodi.texts.append("created")

    chosen = choose_folder(library_store())

    assert library_store().load().get(chosen).parent == ids["folder"]


@pytest.mark.parametrize("answers", [(-1, "", 0), (3, "", 0), (3, "name", -1)])
def test_choose_folder_cancelled_creates_nothing(kodi: FakeKodi, ids: dict[str, str], answers: tuple[int, str, int]) -> None:
    """Cancelling at any step returns an empty id."""
    first, text, parent = answers
    kodi.choices.extend([first, parent])
    kodi.texts.append(text)
    before = library_store().load().items()

    assert choose_folder(library_store()) == ""
    assert library_store().load().items() == before


def test_up_down_and_position_change_the_order(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """Every successful move refreshes the list."""
    manage.move_up(REQUEST, ids["second"])
    manage.move_down(REQUEST, ids["second"])
    kodi.choices.append(0)
    manage.change_position(REQUEST, ids["second"])

    assert kodi.shown_choices == [["folder", "first", "At the end"]]
    assert names() == ["second", "folder", "first"]
    assert kodi.builtins == REFRESH * 3


def test_step_at_the_edge_does_not_refresh(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """Nothing to move."""
    manage.move_up(REQUEST, ids["folder"])

    assert kodi.builtins == []


def test_change_sort_saves_the_choice(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The folder becomes alphabetical."""
    kodi.choices.append(1)

    manage.change_sort(REQUEST, ROOT_ID)

    assert library_store().load().get(ROOT_ID).sort is SortMode.NAME
    assert kodi.builtins == REFRESH


@pytest.mark.parametrize(
    ("key", "question"),
    [
        ("folder", 'Move the folder "folder" and everything inside it (items: 1) to the trash?'),
        ("first", 'Move "first" to the trash?'),
    ],
)
def test_delete_asks_with_the_number_of_items(kodi: FakeKodi, ids: dict[str, str], key: str, question: str) -> None:
    """A full folder says how many items go with it."""
    kodi.confirms.append(True)

    manage.delete(REQUEST, ids[key])

    assert kodi.questions == [question]
    assert library_store().load().is_trashed(ids[key])
    assert kodi.builtins == REFRESH


def test_delete_many_deletes_the_chosen_items_and_counts_their_content(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """One confirmation for everything."""
    kodi.multiple_choices.append([0, 2])
    kodi.confirms.append(True)

    manage.delete_many(REQUEST, ROOT_ID)

    assert kodi.shown_choices == [["folder", "first", "second"]]
    assert kodi.questions == ["Move the chosen items to the trash (items: 3)?"]
    assert names() == ["first"]
    assert kodi.builtins == REFRESH


@pytest.mark.parametrize("answer", [None, [], [0]])
def test_delete_many_cancelled_changes_nothing(kodi: FakeKodi, ids: dict[str, str], answer: list[int] | None) -> None:
    """The list, an empty choice and the confirmation can stop it."""
    kodi.multiple_choices.append(answer)
    kodi.confirms.append(False)

    manage.delete_many(REQUEST, ROOT_ID)

    assert names() == ["folder", "first", "second"]
    assert kodi.builtins == []


@pytest.mark.parametrize(
    "view",
    [
        manage.new_folder,
        manage.rename,
        manage.move,
        manage.copy,
        manage.change_position,
        manage.change_sort,
        manage.delete,
    ],
)
def test_cancelled_views_change_nothing(kodi: FakeKodi, ids: dict[str, str], view: Callable[[Request, str], None]) -> None:
    """No change and no refresh."""
    kodi.texts.append("")
    kodi.choices.append(-1)
    kodi.confirms.append(False)
    before = library_store().load().items()

    view(REQUEST, ids["folder"])

    assert library_store().load().items() == before
    assert kodi.builtins == []


def test_change_content_shows_and_saves_the_choice(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The current value is selected; choosing it again, or nothing, changes nothing."""
    kodi.choices.extend([1, 1, -1])

    for _ in range(3):
        manage.change_content(REQUEST, ids["folder"])

    assert kodi.headings[-1] == "Content type..."
    assert kodi.shown_choices[-1] == ["Automatic", "Films", "Series", "Mixed: films and series"]
    assert kodi.selected[-3:] == [0, 1, 1]
    assert library_store().load().get(ids["folder"]).content is ContentMode.MOVIES
    assert kodi.builtins == REFRESH
