"""Tests of the choice of the items to show."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from resources.lib.favmanager.features import browse, visibility
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID

REQUEST = Request("/")
WIDGET = "Window.IsActive(home)"


@pytest.fixture
def ids(kodi: FakeKodi) -> dict[str, str]:
    """Create a folder with one favourite, and the favourites "first" and "second"; return the ids by name."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "folder")
        items = [
            folder,
            library.add_favourite(folder.id, "inside", "cmd"),
            library.add_favourite(ROOT_ID, "first", "cmd1"),
            library.add_favourite(ROOT_ID, "second", "cmd2"),
        ]
    return {item.name: item.id for item in items}


def page(kodi: FakeKodi, item_id: str = ROOT_ID) -> list[str]:
    """Return the labels of a page without the commands."""
    kodi.show_commands = False
    kodi.entries.clear()
    browse.show_folder(Request(f"/folder/{item_id}", 1), item_id)
    return kodi.labels()


@pytest.mark.parametrize("conditions", [set(), {WIDGET}])
def test_hide_removes_the_item_from_pages_and_widgets(
    kodi: FakeKodi, ids: dict[str, str], conditions: set[str]
) -> None:
    """The same list for the page and for the widget."""
    kodi.true_conditions = conditions

    visibility.hide(REQUEST, ids["first"])

    assert page(kodi) == ["folder", "second"]
    assert kodi.builtins == ["Container.Refresh"]


def test_hidden_folder_is_empty_also_when_a_widget_points_to_it(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The page works, but shows nothing until the folder is shown again."""
    visibility.hide(REQUEST, ids["folder"])

    assert page(kodi, ids["folder"]) == []
    assert kodi.ended == [(1, True)]
    assert not library_store().load().get(ids["inside"]).hidden


def test_choose_shown_starts_from_the_current_state_and_saves_the_ticks(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """Ticked items are shown, the others are hidden."""
    visibility.hide(REQUEST, ids["first"])
    kodi.multiple_choices.append([1])

    visibility.choose_shown(REQUEST, ROOT_ID)

    assert kodi.shown_choices == [["folder", "first", "second"]]
    assert kodi.preselected == [[0, 2]]
    assert page(kodi) == ["first"]


def test_choose_shown_can_hide_everything(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """No tick is an answer, not a cancellation."""
    kodi.multiple_choices.append([])

    visibility.choose_shown(REQUEST, ROOT_ID)

    assert page(kodi) == []


@pytest.mark.parametrize("answer", [None, [0, 1, 2]])
def test_choose_shown_cancelled_or_unchanged_does_not_write(
    kodi: FakeKodi, ids: dict[str, str], answer: list[int] | None
) -> None:
    """The library stays as it was."""
    before = library_store().load().items()
    kodi.multiple_choices.append(answer)

    visibility.choose_shown(REQUEST, ROOT_ID)

    assert library_store().load().items() == before
    assert kodi.builtins == []


def test_choose_shown_ignores_what_was_deleted_in_the_meantime(
    kodi: FakeKodi, ids: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another script can change the library while the list is open."""

    def answer(heading: str, labels: object, selected: object) -> list[int]:
        with library_store().edit() as library:
            library.delete(ids["first"])
        return [0]

    monkeypatch.setattr(visibility.dialogs, "choose_many", answer)

    visibility.choose_shown(REQUEST, ROOT_ID)

    assert page(kodi) == ["folder"]
    assert library_store().load().is_trashed(ids["first"])


def test_choose_shown_in_an_empty_folder_only_tells_it(kodi: FakeKodi) -> None:
    """There is nothing to choose."""
    visibility.choose_shown(REQUEST, ROOT_ID)

    assert kodi.notifications == ["This folder is empty"]
