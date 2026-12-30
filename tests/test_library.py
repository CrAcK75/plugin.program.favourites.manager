"""Tests of the rules of the library."""

from __future__ import annotations

import itertools
from dataclasses import replace

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import PLACE, ROOT_ID, ContentMode, Item, Kind, MediaKind, SortMode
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
    library.update(inner.id, content=ContentMode.MOVIES)
    library.update(leaf.id, media=MediaKind.MOVIE, year=1999)

    result = library.copy(outer.id, ROOT_ID)

    copies = library.descendants(result.id)
    assert result.id != outer.id
    assert result.position > outer.position
    assert names(copies) == ["inner", "leaf"]
    assert (copies[0].content, copies[1].media, copies[1].year) == (ContentMode.MOVIES, MediaKind.MOVIE, 1999)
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


def test_delete_a_full_folder_hides_everything_and_counts_it() -> None:
    """The content goes with the folder, without changing; the root stays."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    sub = library.add_folder(folder.id, "s")
    leaf = library.add_favourite(sub.id, "a", "cmd")

    assert library.delete(folder.id) == 3
    assert library.descendants(ROOT_ID) == []
    assert names(library.trash()) == ["f"]
    assert library.contains(leaf.id) and library.is_trashed(leaf.id)
    for item_id in (folder.id, sub.id, leaf.id):
        assert_error(ErrorCode.ITEM_NOT_FOUND, lambda wanted=item_id: library.get(wanted))
    assert_error(ErrorCode.INVALID_MOVE, lambda: library.delete(ROOT_ID))


def test_restore_brings_back_a_folder_with_its_content_in_the_same_place() -> None:
    """What was deleted before the folder stays in the trash."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    inside = library.add_favourite(folder.id, "a", "cmd")
    early = library.add_favourite(folder.id, "early", "cmd")
    library.add_favourite(ROOT_ID, "b", "cmd")
    library.update(folder.id, content=ContentMode.SERIES)
    library.update(inside.id, media=MediaKind.SERIES, year=2005)
    library.delete(early.id)
    library.delete(folder.id)
    assert names(library.trash()) == ["f", "early"]

    restored = library.restore(folder.id)
    assert (restored.content, library.get(inside.id).media, library.get(inside.id).year) == (ContentMode.SERIES, MediaKind.SERIES, 2005)

    assert restored.stamps["deleted"] > library.get(inside.id).stamps["name"]
    assert names(library.descendants(ROOT_ID)) == ["f", "a", "b"]
    assert names(library.trash()) == ["early"]
    assert_error(ErrorCode.ITEM_NOT_FOUND, lambda: library.restore("nope"))


def test_restore_from_a_folder_still_in_the_trash_goes_to_the_root() -> None:
    """An item restored alone must be reachable, whether it or only its folder was deleted."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    deleted = library.add_favourite(folder.id, "deleted", "cmd")
    inside = library.add_favourite(folder.id, "inside", "cmd")
    library.delete(deleted.id)
    library.delete(folder.id)

    library.restore(deleted.id)
    library.restore(inside.id)

    assert names(library.children(ROOT_ID)) == ["deleted", "inside"]


def test_purge_removes_the_whole_folder_and_only_from_the_trash() -> None:
    """Items deleted before the folder go with it; the ids of the other items are ignored."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    early = library.add_favourite(folder.id, "early", "cmd")
    library.add_favourite(library.add_folder(folder.id, "sub").id, "leaf", "cmd")
    kept = library.add_favourite(ROOT_ID, "kept", "cmd")
    library.delete(early.id)
    library.delete(folder.id)

    library.purge([early.id, folder.id, kept.id, "nope"])

    assert names(library.items()) == names([library.get(kept.id), library.get(ROOT_ID)])


def test_hidden_folder_hides_its_content_without_changing_it() -> None:
    """The items keep their own state and come back with the folder."""
    library = make_library()
    folder = library.add_folder(ROOT_ID, "f")
    shown = library.add_folder(folder.id, "shown")
    hidden = library.add_favourite(folder.id, "hidden", "cmd")
    library.update(hidden.id, hidden=True)
    library.update(folder.id, hidden=True)

    assert library.shown_children(ROOT_ID) == []
    assert library.shown_children(folder.id) == []
    assert library.folders() == []
    assert not library.is_shown(shown.id)
    assert library.get(shown.id) == shown
    assert names(library.children(ROOT_ID)) == ["f"]

    library.update(folder.id, hidden=False)

    assert names(library.shown_children(folder.id)) == ["shown"]
    assert names(library.children(folder.id)) == ["shown", "hidden"]


def test_step_skips_the_items_that_are_not_shown() -> None:
    """One step is always visible to the user."""
    library = make_library()
    first, second, last = three_favourites(library)
    library.update(second.id, hidden=True)

    assert library.step(last.id, -1) is True
    assert names(library.shown_children(ROOT_ID)) == ["c", "a"]
    assert library.step(last.id, 1) is True
    assert names(library.shown_children(ROOT_ID)) == ["a", "c"]
    library.delete(first.id)
    assert library.step(last.id, -1) is False


def test_init_always_shows_the_root() -> None:
    """A wrong file cannot make everything unreachable."""
    library = make_library(Item(ROOT_ID, Kind.FOLDER, parent="", hidden=True, deleted=True))

    assert library.is_shown(ROOT_ID)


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


def test_add_missing_takes_items_out_of_the_trash() -> None:
    """What the user deleted is missing; what the source had in its own trash is not wanted."""
    source = Library()
    folder = source.add_folder(ROOT_ID, "f")
    source.add_favourite(folder.id, "a", "cmd")
    unwanted = source.add_favourite(ROOT_ID, "unwanted", "cmd")
    library = Library(source.items())
    library.delete(folder.id)
    library.delete(unwanted.id)
    source.delete(unwanted.id)

    assert library.add_missing(source.items()) == 2
    assert names(library.descendants(ROOT_ID)) == ["f", "a"]
    assert names(library.trash()) == ["unwanted"]


def test_stamps_always_grow() -> None:
    """A device whose clock is late still makes the latest change."""
    library = Library([Item("a", Kind.FAVOURITE, stamps={"name": 500})], clock=lambda: 7)
    library.update("a", name="new", colour="ff000000")

    assert library.get("a").stamps == {"name": 501, "colour": 7}


def test_adopt_keeps_the_stamps() -> None:
    """The items of a synchronization are not changes of this device."""
    library = make_library()
    three_favourites(library)
    item = Item("x", Kind.FAVOURITE, parent="gone", name="x", stamps={"name": 5})
    library.adopt([item])

    assert library.items() == [library.get(ROOT_ID), replace(item, parent=ROOT_ID)]


def test_ensure_folder_creates_a_folder_and_leaves_a_shown_one_in_its_place() -> None:
    """The name and the parent are used only to create it."""
    library = Library()
    outer = library.add_folder(ROOT_ID, "outer").id
    library.ensure_folder("known", "Known", "icon.png", outer)
    other = library.add_folder(ROOT_ID, "other").id

    folder = library.ensure_folder("known", "New name", parent=other)

    assert (folder.name, folder.icon, folder.parent) == ("Known", "icon.png", outer)


@pytest.mark.parametrize("field", ["hidden", "deleted"])
def test_ensure_folder_leaves_a_folder_that_is_not_shown(field: str) -> None:
    """The folder moves to the given parent, empty when it was in the trash."""
    library = Library()
    outer, home = library.add_folder(ROOT_ID, "outer").id, library.add_folder(ROOT_ID, "home").id
    library.ensure_folder("known", "Known", parent=outer)
    library.add_favourite("known", "old", "old")
    library.update(outer, **{field: True})

    folder = library.ensure_folder("known", "Known", parent=home)

    assert folder.parent == home
    assert library.is_shown("known")
    assert len(library.children("known")) == (1 if field == "hidden" else 0)
