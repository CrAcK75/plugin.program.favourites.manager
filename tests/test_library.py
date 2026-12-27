"""Tests of the rules of the library."""

from __future__ import annotations

import itertools
from dataclasses import replace

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import PLACE, ROOT_ID, Item, Kind, SortMode
from resources.lib.favmanager.model.library import Library, name_key


def make_library(*items: Item) -> Library:
    """Create a library with a counting clock and predictable ids."""
    ticks = itertools.count(1)
    ids = itertools.count(1)
    return Library(items, clock=lambda: next(ticks), id_factory=lambda: f"id{next(ids):02}")


def names(items: list[Item]) -> list[str]:
    """Return the names of some items."""
    return [item.name for item in items]


def assert_error(code: ErrorCode, action) -> None:
    """Check that an action fails with a code."""
    with pytest.raises(AddonError) as caught:
        action()
    assert caught.value.code is code


def three_favourites(library: Library) -> list[Item]:
    """Add the favourites a, b and c to the root."""
    return [library.add_favourite(ROOT_ID, name, f"cmd-{name}") for name in "abc"]


def test_init_without_root_adds_it() -> None:
    """The root folder is always present."""
    assert make_library().get(ROOT_ID).is_folder


def test_init_with_a_missing_or_wrong_parent_moves_the_item_to_the_root() -> None:
    """Orphans and children of favourites are repaired without stamps."""
    library = make_library(
        Item("a", Kind.FAVOURITE, parent="gone", stamps={PLACE: 5}),
        Item("b", Kind.FAVOURITE, parent="a"),
    )

    assert library.get("a").parent == ROOT_ID
    assert library.get("a").stamps == {PLACE: 5}
    assert library.get("b").parent == ROOT_ID


def test_init_with_a_cycle_moves_only_the_item_with_the_lowest_id() -> None:
    """A cycle of two folders is broken at one point."""
    library = make_library(Item("y", Kind.FOLDER, parent="x"), Item("x", Kind.FOLDER, parent="y"))

    assert library.get("x").parent == ROOT_ID
    assert library.get("y").parent == "x"


def test_get_with_unknown_id_raises_item_not_found() -> None:
    """Unknown ids and favourites used as folders are not found."""
    library = make_library()
    favourite = library.add_favourite(ROOT_ID, "a", "cmd")

    assert_error(ErrorCode.ITEM_NOT_FOUND, lambda: library.get("nope"))
    assert_error(ErrorCode.ITEM_NOT_FOUND, lambda: library.children(favourite.id))
    assert_error(ErrorCode.ITEM_NOT_FOUND, lambda: library.add_folder(favourite.id, "x"))


def test_children_with_name_sort_puts_folders_first_ignoring_accents_case_and_tags() -> None:
    """Folders come first and names are compared without decorations."""
    library = make_library()
    library.add_favourite(ROOT_ID, "beta", "1")
    library.add_favourite(ROOT_ID, "[COLOR red]Álfa[/COLOR]", "2")
    library.add_folder(ROOT_ID, "zulu")
    library.add_folder(ROOT_ID, "Écho")
    library.update(ROOT_ID, sort=SortMode.NAME)

    assert names(library.children(ROOT_ID)) == ["Écho", "zulu", "[COLOR red]Álfa[/COLOR]", "beta"]
    assert name_key(" [B]Été[/B] ") == "ete"


def test_descendants_path_and_folders_follow_the_tree() -> None:
    """Folders precede their content and the path starts below the root."""
    library = make_library()
    outer = library.add_folder(ROOT_ID, "outer")
    inner = library.add_folder(outer.id, "inner")
    leaf = library.add_favourite(inner.id, "leaf", "cmd")

    assert names(library.descendants(ROOT_ID)) == ["outer", "inner", "leaf"]
    assert names(library.path(leaf.id)) == ["outer", "inner", "leaf"]
    assert library.path(ROOT_ID) == []
    assert names(library.folders()) == ["outer", "inner"]


def test_find_command_with_duplicates_returns_the_first() -> None:
    """The first favourite with the command wins."""
    library = make_library()
    first = library.add_favourite(ROOT_ID, "a", "same")
    library.add_favourite(ROOT_ID, "b", "same")

    assert library.find_command(ROOT_ID, "same") == first
    assert library.find_command(ROOT_ID, "other") is None


def test_add_without_position_appends_and_stamps_the_non_default_fields() -> None:
    """A new item goes last and records when its values were set."""
    library = make_library()
    first = library.add_favourite(ROOT_ID, "a", "cmd")
    second = library.add_folder(ROOT_ID, "b")

    assert first.position < second.position
    assert first.stamps == {PLACE: 1, "name": 1, "command": 1}
    assert second.stamps == {PLACE: 2, "name": 2}


def test_add_with_stamps_keeps_them_and_with_a_known_id_raises() -> None:
    """Imported stamps are preserved and ids are unique."""
    library = make_library()
    item = library.add(Item("a", Kind.FAVOURITE, name="a", stamps={"name": 99}))

    assert item.stamps == {"name": 99}
    with pytest.raises(ValueError):
        library.add(Item("a", Kind.FOLDER))


def test_update_with_some_new_values_stamps_only_those() -> None:
    """Unchanged values keep their stamp."""
    library = make_library()
    item = library.add_favourite(ROOT_ID, "a", "cmd")

    changed = library.update(item.id, name="a", icon="i.png")

    assert changed.stamps == {PLACE: 1, "name": 1, "command": 1, "icon": 2}
    assert library.update(item.id, icon="i.png") is changed
    with pytest.raises(ValueError):
        library.update(item.id, parent=ROOT_ID)


def test_move_to_another_folder_appends_and_stamps_the_place() -> None:
    """Moving changes only the place."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    item = library.add_favourite(ROOT_ID, "a", "cmd")

    moved = library.move(item.id, folder.id)

    assert moved.parent == folder.id
    assert moved.stamps == {PLACE: 3, "name": 2, "command": 2}
    assert library.move(item.id, folder.id) is moved


def test_move_and_copy_inside_a_descendant_raise_invalid_move() -> None:
    """A folder cannot contain itself and the root cannot move."""
    library = make_library()
    outer = library.add_folder(ROOT_ID, "outer")
    inner = library.add_folder(outer.id, "inner")

    for action in (library.move, library.copy):
        assert_error(ErrorCode.INVALID_MOVE, lambda act=action: act(outer.id, inner.id))
        assert_error(ErrorCode.INVALID_MOVE, lambda act=action: act(outer.id, outer.id))
        assert_error(ErrorCode.INVALID_MOVE, lambda act=action: act(ROOT_ID, outer.id))


def test_copy_of_a_folder_copies_its_whole_content_with_new_ids() -> None:
    """The copy keeps the positions of the descendants and has new stamps."""
    library = make_library()
    outer = library.add_folder(ROOT_ID, "outer")
    inner = library.add_folder(outer.id, "inner")
    leaf = library.add_favourite(inner.id, "leaf", "cmd")

    result = library.copy(outer.id, ROOT_ID)

    copies = library.descendants(result.id)
    assert result.id != outer.id
    assert result.position > outer.position
    assert names(copies) == ["inner", "leaf"]
    assert {item.id for item in copies}.isdisjoint({inner.id, leaf.id})
    assert [item.position for item in copies] == [inner.position, leaf.position]
    assert copies[1].stamps[PLACE] > leaf.stamps[PLACE]


@pytest.mark.parametrize(
    ("moved", "before", "expected"),
    [("c", "a", "cab"), ("a", "c", "bac"), ("a", "", "bca")],
)
def test_place_before_reorders_and_stamps_only_the_moved_item(moved: str, before: str, expected: str) -> None:
    """Start, middle and end of the folder."""
    library = make_library()
    items = {item.name: item for item in three_favourites(library)}

    library.place_before(items[moved].id, items[before].id if before else "")

    assert "".join(names(library.children(ROOT_ID))) == expected
    for name, item in items.items():
        assert (library.get(item.id).stamps != item.stamps) is (name == moved)


def test_place_before_with_equal_positions_spreads_them_first() -> None:
    """Ties are resolved in the current order."""
    library = make_library(*[Item(name, Kind.FAVOURITE, name=name, position="V") for name in "abc"])

    library.place_before("c", "b")

    assert names(library.children(ROOT_ID)) == ["a", "c", "b"]
    assert len({item.position for item in library.children(ROOT_ID)}) == 3


def test_place_before_a_sibling_of_another_folder_raises_item_not_found() -> None:
    """Only siblings are valid references."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    inside = library.add_favourite(folder.id, "a", "cmd")
    outside = library.add_favourite(ROOT_ID, "b", "cmd")

    assert_error(ErrorCode.ITEM_NOT_FOUND, lambda: library.place_before(outside.id, inside.id))


def test_step_moves_by_one_and_stops_at_the_edges() -> None:
    """Up and down, with nothing to do at the borders."""
    library = make_library()
    first, _, last = three_favourites(library)

    assert library.step(first.id, -1) is False
    assert library.step(last.id, 1) is False
    assert library.step(first.id, 1) is True
    assert names(library.children(ROOT_ID)) == ["b", "a", "c"]
    assert library.step(last.id, -1) is True
    assert names(library.children(ROOT_ID)) == ["b", "c", "a"]


def test_delete_a_full_folder_removes_everything_and_counts_it() -> None:
    """The content goes with the folder; the root stays."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    sub = library.add_folder(folder.id, "s")
    library.add_favourite(sub.id, "a", "cmd")

    assert library.delete(folder.id) == 3
    assert [item.id for item in library.items()] == [ROOT_ID]
    assert_error(ErrorCode.INVALID_MOVE, lambda: library.delete(ROOT_ID))


def test_replace_all_stamps_only_the_fields_that_change() -> None:
    """The synchronization sees a restore as a change made now."""
    times = iter([1, 2, 3, 100])
    library = Library(clock=lambda: next(times))
    same, changed = library.add_folder(ROOT_ID, "same"), library.add_folder(ROOT_ID, "old")
    removed = library.add_folder(ROOT_ID, "removed")
    new = Item("new", Kind.FAVOURITE, name="n", command="c", position="z", stamps={"name": 5})

    library.replace_all([same, replace(changed, name="new name", stamps={}), new])

    assert not library.contains(removed.id)
    assert library.get(same.id) == same
    assert library.get(changed.id).stamps == {**changed.stamps, "name": 100}
    assert library.get("new").stamps == {"name": 100, "command": 100, PLACE: 100}


def test_add_missing_leaves_the_present_items() -> None:
    """Folders are added before their content, and nothing twice."""
    source = Library()
    folder = source.add_folder(ROOT_ID, "f")
    source.add_favourite(folder.id, "a", "cmd")
    library = Library()

    assert library.add_missing(source.items()) == 2
    library.update(folder.id, name="renamed")
    assert library.add_missing(source.items()) == 0
    assert [item.name for item in library.descendants(ROOT_ID)] == ["renamed", "a"]
