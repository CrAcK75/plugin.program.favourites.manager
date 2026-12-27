"""Three-way merge of the libraries of two devices: only rules, without files, network and Kodi.

Both libraries are compared with the base, the last content that they had in common, so the merge knows who changed
what without looking at the clocks. The stamps choose only between two changes of the same field, and take the place of
the base for the items that it does not have.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from resources.lib.favmanager.model.item import PLACE, ROOT_ID, VALUE_FIELDS, Item
from resources.lib.favmanager.model.library import Library, deleted_at

# From this number of items that disappear together, a merge needs a safety copy.
MANY_ITEMS = 10
_FIELDS = (*VALUE_FIELDS, PLACE)


@dataclass(frozen=True)
class Discarded:
    """The value of a field that lost against the change of the other device."""

    item_id: str
    field: str
    value: object


@dataclass(frozen=True)
class Merge:
    """Result of a merge: the items, ordered by id, and what was discarded."""

    items: list[Item]
    discarded: list[Discarded]


@dataclass(frozen=True)
class Losses:
    """How many items leave the folders, for the trash or for good, and how many there were before."""

    count: int
    total: int

    @property
    def are_many(self) -> bool:
        """Tell whether many items, or all of them, disappear."""
        return self.count >= MANY_ITEMS or 0 < self.total <= self.count


def merge(base: Iterable[Item] | None, local: Iterable[Item], remote: Iterable[Item]) -> Merge:
    """Merge the changes made to two copies of a library.

    - Different fields of the same item are merged; when both changed the same one, the latest change wins.
    - A change wins over a deletion: what one side added, changed or restored stays, with the folders that contain it,
      even when the other side put them into the trash or removed them for good. A folder saved in this way keeps all
      its content.
    - An item of the base that one side no longer has was removed there for good: it disappears.
    - Two folders moved one inside the other go back to the root.

    The result does not depend on the order of the two sides.

    Args:
        base: The last common content, None when it is not known: then nothing is removed.
        local: One copy.
        remote: The other copy.

    Returns:
        The merged items and the discarded values.
    """
    known = None if base is None else Library(base)
    here, there = Library(local), Library(remote)
    touched_here, touched_there = _touched(here, there, known), _touched(there, here, known)
    kept = _kept(here, there, touched_here) | _kept(there, here, touched_there)
    before, ours, theirs = _by_id(known), _by_id(here), _by_id(there)
    items: dict[str, Item] = {}
    discarded: list[Discarded] = []
    for item_id in sorted({*ours, *theirs}):
        mine, other = ours.get(item_id), theirs.get(item_id)
        if mine and other:
            items[item_id] = _merge_item(before.get(item_id), mine, other, discarded)
        elif item_id not in before or item_id in kept:
            items[item_id] = mine or theirs[item_id]
    merged = Library(items.values())
    items = _by_id(merged)
    for item_id in sorted(touched_here | touched_there):
        for item in merged.chain(item_id):
            if items[item.id].deleted:
                items[item.id] = replace(item, deleted=False)
                discarded.append(Discarded(item.id, "deleted", True))
    return Merge(list(items.values()), discarded)


def count_losses(before: Library, after: Library) -> Losses:
    """Count the items that are in the folders of a library and no longer in those of another one."""
    present = [item.id for item in before.items() if item.id != ROOT_ID and not before.is_trashed(item.id)]
    gone = [item_id for item_id in present if not after.contains(item_id) or after.is_trashed(item_id)]
    return Losses(len(gone), len(present))


def _touched(side: Library, other: Library, known: Library | None) -> set[str]:
    """Return the items out of the trash that a side added, changed or restored.

    Without the base of an item, a deletion of the other side wins only if it is later than every change.
    """
    before = _by_id(known)
    result = set()
    for item in side.items():
        if item.id == ROOT_ID or side.is_trashed(item.id):
            continue
        if known is not None and item.id in before:
            old = before[item.id]
            changed = known.is_trashed(item.id) or any(_value(item, name) != _value(old, name) for name in _FIELDS)
        elif other.contains(item.id):
            removals = [deleted_at(folder) for folder in other.chain(item.id) if folder.deleted]
            changed = max(item.stamps.values(), default=0) > max(removals, default=0)
        else:
            changed = True
        if changed:
            result.add(item.id)
    return result


def _kept(side: Library, other: Library, touched: Iterable[str]) -> set[str]:
    """Return the items of a side that stay although the other side does not have them.

    They are the touched ones, the folders above them and all the content of the folders saved in this way.
    """
    saved = {item.id for item_id in touched for item in side.chain(item_id) if not other.contains(item.id)}
    return {item.id for item in side.items() if any(folder.id in saved for folder in side.chain(item.id))}


def _merge_item(old: Item | None, mine: Item, other: Item, discarded: list[Discarded]) -> Item:
    """Merge an item field by field.

    Args:
        old: The item of the base, None when it is not known.
        mine: The item of a side.
        other: The item of the other side.
        discarded: Receives the values that lost a conflict.

    Returns:
        The merged item.
    """
    values: dict[str, Any] = {}
    stamps: dict[str, int] = {}
    for name in _FIELDS:
        first = (mine.stamps.get(name, 0), _value(mine, name))
        second = (other.stamps.get(name, 0), _value(other, name))
        if first[1] == second[1]:
            winner = max(first[0], second[0]), first[1]
        elif old is not None and first[1] == _value(old, name):
            winner = second
        elif old is not None and second[1] == _value(old, name):
            winner = first
        else:
            # With the same stamp any choice is good, if it is the same on every device.
            loser, winner = sorted((first, second), key=lambda entry: (entry[0], repr(entry[1])))
            discarded.append(Discarded(mine.id, name, loser[1]))
        if winner[0]:
            stamps[name] = winner[0]
        values[name] = winner[1]
    parent, position = values.pop(PLACE)
    kind = mine.kind if mine.is_folder else other.kind
    return Item(mine.id, kind, parent=parent, position=position, stamps=stamps, **values)


def _value(item: Item, name: str) -> object:
    """Return the value of a field, or the pair (parent, position) for ``PLACE``."""
    return (item.parent, item.position) if name == PLACE else getattr(item, name)


def _by_id(library: Library | None) -> dict[str, Item]:
    """Return the items of a library by id, none without a library."""
    return {} if library is None else {item.id: item for item in library.items()}
