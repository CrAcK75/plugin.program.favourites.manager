"""Tests of the merge of two copies of the library."""

from __future__ import annotations

import contextlib
import itertools
import random
from collections.abc import Iterable
from typing import Callable

import pytest

from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.model.item import ROOT_ID, ContentMode, Item, MediaKind, SortMode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.merge import Discarded, Losses, count_losses, merge


class Devices:
    """A common base and the copies of two devices that change it. The clock moves at every change."""

    def __init__(self) -> None:
        self.time = itertools.count(1000, 10)
        self.ids = itertools.count(1)
        self.base = self.library([])
        self.folder = self.base.add_folder(ROOT_ID, "Folder").id
        self.inner = self.base.add_folder(self.folder, "Inner").id
        self.item = self.base.add_favourite(self.folder, "Item", "cmd").id
        self.other = self.base.add_favourite(self.folder, "Other", "other").id
        self.here = self.library(self.base.items())
        self.there = self.library(self.base.items())

    def library(self, items: Iterable[Item]) -> Library:
        """Return a library with the clock and the ids of the test."""
        return Library(items, lambda: next(self.time), lambda: f"id{next(self.ids)}")

    def merged(self, with_base: bool = True) -> Library:
        """Merge the two copies, checking that their order does not matter."""
        base = self.base.items() if with_base else None
        result = merge(base, self.here.items(), self.there.items())
        assert merge(base, self.there.items(), self.here.items()).items == result.items
        return Library(result.items)


@pytest.fixture
def devices() -> Devices:
    """Return two devices with the same library: Folder (Inner, Item, Other)."""
    return Devices()


def test_changes_of_different_fields_are_merged(devices: Devices) -> None:
    """Every field is merged on its own, also in the same item."""
    devices.here.update(devices.item, name="New name")
    devices.there.update(devices.item, colour="ff112233", hidden=True)
    devices.there.move(devices.item, devices.inner)
    devices.here.update(ROOT_ID, sort=SortMode.NAME)
    devices.here.update(devices.other, media=MediaKind.MOVIE, year=1999)
    devices.there.update(devices.other, description="Plot")
    devices.there.update(devices.folder, content=ContentMode.MOVIES)
    merged = devices.merged()

    other = merged.get(devices.other)
    assert (other.media, other.year, other.description) == (MediaKind.MOVIE, 1999, "Plot")
    assert merged.get(devices.folder).content is ContentMode.MOVIES

    item = merged.get(devices.item)
    assert (item.name, item.colour, item.hidden, item.parent) == ("New name", "ff112233", True, devices.inner)
    assert merged.get(ROOT_ID).sort is SortMode.NAME


def test_the_latest_change_of_the_same_field_wins(devices: Devices) -> None:
    """The other value is reported, for the log."""
    devices.here.update(devices.item, name="First")
    devices.there.update(devices.item, name="Second")
    result = merge(devices.base.items(), devices.here.items(), devices.there.items())

    assert Library(result.items).get(devices.item).name == "Second"
    assert result.discarded == [Discarded(devices.item, "name", "First")]


def test_a_late_clock_does_not_undo_the_only_change(devices: Devices) -> None:
    """The base tells who changed the field: the stamps are not used."""
    late = Library(devices.base.items(), lambda: 1)
    late.update(devices.item, name="Changed")
    result = merge(devices.base.items(), late.items(), devices.there.items())

    assert Library(result.items).get(devices.item).name == "Changed"
    assert result.discarded == []


def test_same_stamp_gives_the_same_result_on_both_sides(devices: Devices) -> None:
    """The choice is arbitrary but it does not depend on the device."""
    here, there = (Library(devices.base.items(), lambda: 9000) for _ in range(2))
    here.update(devices.item, name="A")
    there.update(devices.item, name="B")

    first = merge(devices.base.items(), here.items(), there.items())
    assert first.items == merge(devices.base.items(), there.items(), here.items()).items


def test_a_deletion_reaches_the_other_device(devices: Devices) -> None:
    """The item goes into the trash; a restore comes back in the same way."""
    devices.here.delete(devices.item)
    merged = devices.merged()
    assert merged.is_trashed(devices.item)

    devices.base = devices.library(merged.items())
    devices.here, devices.there = devices.library(merged.items()), devices.library(merged.items())
    devices.there.restore(devices.item)
    assert devices.merged().get(devices.item).parent == devices.folder


@pytest.mark.parametrize("purged", [False, True])
@pytest.mark.parametrize(
    "change",
    [
        lambda devices: devices.there.update(devices.item, name="Changed"),
        lambda devices: devices.there.update(devices.item, hidden=True),
        lambda devices: devices.there.move(devices.item, ROOT_ID),
    ],
)
def test_a_change_wins_over_a_deletion(devices: Devices, change: Callable[[Devices], Item], purged: bool) -> None:
    """Whether the item is in the trash or has been removed for good."""
    devices.here.delete(devices.item)
    if purged:
        devices.here.purge([devices.item])
    changed = change(devices)

    merged = devices.merged().get(devices.item)
    assert (merged.name, merged.hidden, merged.parent) == (changed.name, changed.hidden, changed.parent)


@pytest.mark.parametrize("purged", [False, True])
def test_something_new_in_a_deleted_folder_saves_it(devices: Devices, purged: bool) -> None:
    """The folder comes back with the folders above it and all its content."""
    devices.here.delete(devices.folder)
    if purged:
        devices.here.purge([devices.folder])
    added = devices.there.add_favourite(devices.inner, "New", "new").id
    merged = devices.merged()

    assert [item.name for item in merged.path(added)] == ["Folder", "Inner", "New"]
    assert {devices.item, devices.other} <= {item.id for item in merged.children(devices.folder)}


def test_a_folder_changed_only_by_who_deleted_it_stays_deleted(devices: Devices) -> None:
    """The last action of that device was the deletion."""
    devices.here.update(devices.item, name="Changed")
    devices.here.delete(devices.folder)

    assert devices.merged().is_trashed(devices.item)


def test_a_removal_for_good_reaches_the_other_device(devices: Devices) -> None:
    """Also when the other device had put the item into the trash too."""
    devices.here.delete(devices.item)
    devices.here.purge([devices.item])
    devices.there.delete(devices.item)

    assert not devices.merged().contains(devices.item)


def test_a_restored_folder_wins_over_its_removal_for_good(devices: Devices) -> None:
    """It keeps the content, although the content itself has not changed."""
    devices.base.delete(devices.folder)
    devices.here, devices.there = (devices.library(devices.base.items()) for _ in range(2))
    devices.here.purge([devices.folder])
    devices.there.restore(devices.folder)

    assert len(devices.merged().descendants(devices.folder)) == 3


def test_without_a_base_nothing_is_removed(devices: Devices) -> None:
    """First synchronization, or a base that was lost: the two libraries are joined."""
    devices.here.delete(devices.item)
    devices.here.purge([devices.item])
    mine = devices.here.add_favourite(ROOT_ID, "Mine", "mine").id
    theirs = devices.there.add_favourite(ROOT_ID, "Theirs", "theirs").id
    merged = devices.merged(with_base=False)

    assert all(not merged.is_trashed(item_id) for item_id in (mine, theirs, devices.item, devices.other))


def test_without_a_base_the_latest_action_wins(devices: Devices) -> None:
    """A deletion wins over older changes, a newer change wins over it."""
    devices.there.update(devices.item, name="Older")
    devices.here.delete(devices.item)
    devices.here.delete(devices.other)
    devices.there.update(devices.other, name="Newer")
    merged = devices.merged(with_base=False)

    assert merged.is_trashed(devices.item)
    assert merged.get(devices.other).name == "Newer"


def test_crossed_moves_go_back_to_the_root(devices: Devices) -> None:
    """Two folders moved one inside the other: no item is lost."""
    second = devices.base.add_folder(ROOT_ID, "Second").id
    devices.here, devices.there = (devices.library(devices.base.items()) for _ in range(2))
    devices.here.move(devices.folder, second)
    devices.there.move(second, devices.folder)
    merged = devices.merged()

    assert len(merged.descendants(ROOT_ID)) == 5


def test_nothing_changes_without_changes(devices: Devices) -> None:
    """The copy that did not change takes the other one exactly as it is."""
    devices.there.update(devices.item, name="Changed")
    devices.there.delete(devices.inner)
    items = devices.there.items()

    assert merge(devices.base.items(), devices.here.items(), items).items == items
    assert merge(items, items, items).items == items


@pytest.mark.parametrize("seed", range(40))
def test_random_changes(seed: int) -> None:
    """Whatever the two devices do: same result on both, and what is new on one of them is never lost."""
    chance = random.Random(seed)
    devices = Devices()
    added = [change_at_random(chance, device) for device in (devices.here, devices.there) for _ in range(12)]
    merged = devices.merged()

    for library in (devices.here, devices.there):
        for item_id in filter(None, added):
            if library.contains(item_id) and not library.is_trashed(item_id):
                assert not merged.is_trashed(item_id)


def change_at_random(chance: random.Random, library: Library) -> str:
    """Make one change; return the id of the new item, empty for the other changes."""
    ids = [item.id for item in library.items() if item.id != ROOT_ID]
    folders = [ROOT_ID, *(item.id for item in library.descendants(ROOT_ID) if item.is_folder)]
    alive = [item.id for item in library.descendants(ROOT_ID)]
    action = chance.randrange(8)
    if action <= 1 or not alive:
        return library.add_favourite(chance.choice(folders), f"new {len(ids)}", f"cmd {len(ids)}").id
    if action == 2:
        return library.add_folder(chance.choice(folders), f"folder {len(ids)}").id
    if action == 3:
        library.update(chance.choice(alive), name=f"name {chance.random()}", hidden=chance.random() < 0.3)
    elif action == 4:
        with contextlib.suppress(AddonError):
            library.move(chance.choice(alive), chance.choice(folders))
    elif action == 5:
        library.delete(chance.choice(alive))
    elif action == 6 and library.trash():
        library.restore(chance.choice(library.trash()).id)
    elif library.trash():
        library.purge([chance.choice(library.trash()).id])
    return ""


def test_losses(devices: Devices) -> None:
    """Items in the trash and removed for good count, hidden ones do not."""
    devices.here.update(devices.other, hidden=True)
    devices.here.delete(devices.item)
    assert count_losses(devices.there, devices.here) == Losses(1, 4)

    devices.here.purge([devices.item])
    devices.here.delete(devices.folder)
    assert count_losses(devices.there, devices.here) == Losses(4, 4)


@pytest.mark.parametrize(("count", "total", "many"), [(0, 0, False), (0, 5, False), (4, 5, False), (5, 5, True), (10, 90, True)])
def test_many_losses(count: int, total: int, many: bool) -> None:
    """From ten items, or all of them."""
    assert Losses(count, total).are_many is many
