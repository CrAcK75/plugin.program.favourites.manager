"""The library: a flat set of folders and favourites linked by their ``parent``."""

from __future__ import annotations

import re
import time
import unicodedata
import uuid
from collections.abc import Iterable
from dataclasses import replace
from typing import Callable

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import PLACE, ROOT_ID, VALUE_FIELDS, Item, Kind, SortMode
from resources.lib.favmanager.model.position import key_between, spread_keys

_TAGS = re.compile(r"\[/?(?:B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE|COLOR|CR)(?:\s[^\]]*)?\]", re.IGNORECASE)
_DEFAULTS = Item(id="", kind=Kind.FOLDER)


def now_ms() -> int:
    """Return the current UTC time in milliseconds."""
    return int(time.time() * 1000)


def new_id() -> str:
    """Return a new random item id."""
    return str(uuid.uuid4())


def name_key(name: str) -> str:
    """Return the sort key of a name: without Kodi tags, accents, case and surrounding spaces.

    Args:
        name: The name as shown in Kodi.

    Returns:
        The key.
    """
    decomposed = unicodedata.normalize("NFKD", _TAGS.sub("", name))
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold().strip()


def _manual_key(item: Item) -> tuple[str, str]:
    """Return the key of the manual order."""
    return item.position, item.id


def _restamped(current: Item | None, item: Item, now: int) -> Item:
    """Return an item with the stamps of the current one, updated for the fields that differ.

    Args:
        current: The item with the same id, None when there is none.
        item: The new values.
        now: The stamp of the changes.

    Returns:
        The item to store.
    """
    base = current if current is not None and current.kind is item.kind else _DEFAULTS
    stamps = dict(base.stamps)
    stamps.update({name: now for name in VALUE_FIELDS if getattr(item, name) != getattr(base, name)})
    if item.id != ROOT_ID and (base is _DEFAULTS or (item.parent, item.position) != (base.parent, base.position)):
        stamps[PLACE] = now
    return replace(item, stamps=stamps)


class Library:
    """Folders and favourites, with the root folder always present.

    Args:
        items: The stored items. Items that cannot be reached from the root are moved under it.
        clock: Source of the UTC milliseconds recorded in the stamps.
        id_factory: Source of the ids of the new items.
    """

    def __init__(
        self,
        items: Iterable[Item] = (),
        clock: Callable[[], int] = now_ms,
        id_factory: Callable[[], str] = new_id,
    ) -> None:
        self._clock = clock
        self._id_factory = id_factory
        self._items = {item.id: item for item in items}
        if ROOT_ID not in self._items:
            self._items[ROOT_ID] = Item(ROOT_ID, Kind.FOLDER, parent="")
        self._repair()

    def items(self) -> list[Item]:
        """Return every item, root included, ordered by id."""
        return [self._items[item_id] for item_id in sorted(self._items)]

    def contains(self, item_id: str) -> bool:
        """Tell whether an item exists."""
        return item_id in self._items

    def get(self, item_id: str) -> Item:
        """Return an item.

        Args:
            item_id: Id of the item.

        Returns:
            The item.

        Raises:
            AddonError: ``ITEM_NOT_FOUND`` if the id is unknown.
        """
        try:
            return self._items[item_id]
        except KeyError:
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id) from None

    def children(self, folder_id: str) -> list[Item]:
        """Return the content of a folder in its sort order.

        Args:
            folder_id: Id of the folder.

        Returns:
            The direct children.
        """
        folder = self._folder(folder_id)
        children = self._members(folder_id)
        if folder.sort is SortMode.NAME:
            return sorted(children, key=lambda item: (not item.is_folder, name_key(item.name), item.id))
        return sorted(children, key=_manual_key)

    def descendants(self, item_id: str) -> list[Item]:
        """Return everything below an item, every folder before its content.

        Args:
            item_id: Id of the item, not included in the result.

        Returns:
            The descendants.
        """
        if not self.get(item_id).is_folder:
            return []
        result = []
        for child in self.children(item_id):
            result.append(child)
            result.extend(self.descendants(child.id))
        return result

    def path(self, item_id: str) -> list[Item]:
        """Return the items from the first one below the root down to the item, empty for the root."""
        item = self.get(item_id)
        result = []
        while item.id != ROOT_ID:
            result.append(item)
            item = self.get(item.parent)
        result.reverse()
        return result

    def folders(self) -> list[Item]:
        """Return every folder but the root, depth first in the order of the folders."""
        return [item for item in self.descendants(ROOT_ID) if item.is_folder]

    def find_command(self, folder_id: str, command: str) -> Item | None:
        """Return the first favourite of a folder with a command, or None."""
        for item in self.children(folder_id):
            if not item.is_folder and item.command == command:
                return item
        return None

    def add(self, item: Item) -> Item:
        """Add an item to its parent folder.

        Args:
            item: The item. An empty ``position`` puts it at the end; empty ``stamps`` are recorded now.

        Returns:
            The stored item.

        Raises:
            ValueError: If the id is already present.
        """
        if item.id in self._items:
            raise ValueError(f"Duplicate item id {item.id!r}")
        self._folder(item.parent)
        if not item.position:
            item = replace(item, position=self._end_position(item.parent))
        if not item.stamps:
            now = self._clock()
            changed = [name for name in VALUE_FIELDS if getattr(item, name) != getattr(_DEFAULTS, name)]
            item = replace(item, stamps={name: now for name in [PLACE, *changed]})
        self._items[item.id] = item
        return item

    def add_folder(self, parent: str, name: str) -> Item:
        """Create a folder at the end of another one."""
        return self.add(Item(self._id_factory(), Kind.FOLDER, parent=parent, name=name))

    def add_favourite(self, parent: str, name: str, command: str, icon: str = "", fanart: str = "") -> Item:
        """Create a favourite at the end of a folder."""
        item = Item(
            self._id_factory(),
            Kind.FAVOURITE,
            parent=parent,
            name=name,
            command=command,
            icon=icon,
            fanart=fanart,
        )
        return self.add(item)

    def update(self, item_id: str, **changes: object) -> Item:
        """Change the values of an item, stamping only the fields that really change.

        Args:
            item_id: Id of the item.
            **changes: New values of fields of ``VALUE_FIELDS``.

        Returns:
            The stored item.

        Raises:
            ValueError: If a key is not a value field.
        """
        unknown = [name for name in changes if name not in VALUE_FIELDS]
        if unknown:
            raise ValueError(f"Unknown fields: {', '.join(unknown)}")
        item = self.get(item_id)
        changed = {name: value for name, value in changes.items() if getattr(item, name) != value}
        if not changed:
            return item
        return self._store(item, changed, self._clock(), *changed)

    def move(self, item_id: str, folder_id: str) -> Item:
        """Move an item to the end of another folder.

        Args:
            item_id: Id of the item.
            folder_id: Id of the destination.

        Returns:
            The stored item.

        Raises:
            AddonError: ``INVALID_MOVE`` for the root or for a folder placed inside itself.
        """
        item = self.get(item_id)
        self._check_destination(item_id, folder_id)
        if item.parent == folder_id:
            return item
        changes: dict[str, object] = {"parent": folder_id, "position": self._end_position(folder_id)}
        return self._store(item, changes, self._clock(), PLACE)

    def copy(self, item_id: str, folder_id: str) -> Item:
        """Copy an item and all its content, with new ids and stamps, to the end of a folder.

        Args:
            item_id: Id of the item.
            folder_id: Id of the destination.

        Returns:
            The copy of the item.

        Raises:
            AddonError: ``INVALID_MOVE`` for the root or for a folder placed inside itself.
        """
        item = self.get(item_id)
        self._check_destination(item_id, folder_id)
        descendants = self.descendants(item_id)
        result = self.add(replace(item, id=self._id_factory(), parent=folder_id, position="", stamps={}))
        new_ids = {item_id: result.id}
        for child in descendants:
            copied = replace(child, id=self._id_factory(), parent=new_ids[child.parent], stamps={})
            new_ids[child.id] = self.add(copied).id
        return result

    def place_before(self, item_id: str, sibling_id: str) -> Item:
        """Move an item before a sibling in the manual order.

        Args:
            item_id: Id of the item.
            sibling_id: Id of the sibling, empty to move the item to the end.

        Returns:
            The stored item.

        Raises:
            AddonError: ``ITEM_NOT_FOUND`` if the sibling is in another folder.
        """
        item = self.get(item_id)
        ordered = self._manual_order(item.parent)
        others = [other for other in ordered if other.id != item_id]
        if sibling_id and self.get(sibling_id).parent != item.parent:
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, sibling_id)
        if sibling_id == item_id:
            return item
        index = [other.id for other in others].index(sibling_id) if sibling_id else len(others)
        if ordered.index(item) == index:
            return item
        now = self._clock()
        low = others[index - 1].position if index else ""
        high = others[index].position if index < len(others) else ""
        if index < len(others) and low >= high:
            self._spread(ordered, now)
            item = self.get(item_id)
            others = [self.get(other.id) for other in others]
            low = others[index - 1].position if index else ""
            high = others[index].position
        return self._store(item, {"position": key_between(low, high)}, now, PLACE)

    def step(self, item_id: str, offset: int) -> bool:
        """Move an item by one place in the manual order.

        Args:
            item_id: Id of the item.
            offset: -1 to move it up, 1 to move it down.

        Returns:
            False if the item is already at that edge.
        """
        ids = [item.id for item in self._manual_order(self.get(item_id).parent)]
        index = ids.index(item_id)
        if not 0 <= index + offset < len(ids):
            return False
        before = index - 1 if offset < 0 else index + 2
        self.place_before(item_id, ids[before] if before < len(ids) else "")
        return True

    def delete(self, item_id: str) -> int:
        """Delete an item and all its content.

        Args:
            item_id: Id of the item.

        Returns:
            How many items were deleted.

        Raises:
            AddonError: ``INVALID_MOVE`` for the root.
        """
        self.get(item_id)
        if item_id == ROOT_ID:
            raise AddonError(ErrorCode.INVALID_MOVE, item_id)
        doomed = [item_id, *(item.id for item in self.descendants(item_id))]
        for doomed_id in doomed:
            del self._items[doomed_id]
        return len(doomed)

    def replace_all(self, items: Iterable[Item]) -> None:
        """Make the content equal to other items, stamping now only the fields that really change.

        Args:
            items: The new content. Items that cannot be reached from the root are moved under it.
        """
        now = self._clock()
        current = self._items
        self._items = {item.id: _restamped(current.get(item.id), item, now) for item in Library(items).items()}

    def add_missing(self, items: Iterable[Item]) -> int:
        """Add the items whose id is not present, leaving the others as they are.

        Args:
            items: The items. The ones that cannot be reached from the root are added under it.

        Returns:
            How many items were added.
        """
        missing = [item for item in Library(items).descendants(ROOT_ID) if not self.contains(item.id)]
        for item in missing:
            self.add(replace(item, stamps={}))
        return len(missing)

    def _folder(self, folder_id: str) -> Item:
        """Return a folder, raising ``ITEM_NOT_FOUND`` for unknown ids and favourites."""
        folder = self.get(folder_id)
        if not folder.is_folder:
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, folder_id)
        return folder

    def _members(self, folder_id: str) -> list[Item]:
        """Return the direct children of a folder, unordered."""
        return [item for item in self._items.values() if item.parent == folder_id]

    def _manual_order(self, folder_id: str) -> list[Item]:
        """Return the content of a folder in the manual order, whatever its sort mode."""
        self._folder(folder_id)
        return sorted(self._members(folder_id), key=_manual_key)

    def _end_position(self, folder_id: str) -> str:
        """Return the position key after the last item of a folder."""
        return key_between(max((item.position for item in self._members(folder_id)), default=""), "")

    def _check_destination(self, item_id: str, folder_id: str) -> None:
        """Refuse to move or copy the root, or a folder inside itself."""
        self._folder(folder_id)
        inside = any(folder.id == item_id for folder in self.path(folder_id))
        if item_id == ROOT_ID or inside:
            raise AddonError(ErrorCode.INVALID_MOVE, item_id)

    def _store(self, item: Item, changes: dict[str, object], now: int, *stamped: str) -> Item:
        """Save new values of an item and record when the stamped keys changed."""
        stamps = {**item.stamps, **{name: now for name in stamped}}
        result = replace(item, stamps=stamps, **changes)  # type: ignore[arg-type]
        self._items[result.id] = result
        return result

    def _spread(self, ordered: list[Item], now: int) -> None:
        """Give evenly spaced positions to the items of a folder, stamping those that change."""
        for item, position in zip(ordered, spread_keys(len(ordered))):
            if item.position != position:
                self._store(item, {"position": position}, now, PLACE)

    def _repair(self) -> None:
        """Move under the root the items that cannot be reached from it, without touching the stamps."""
        for item in list(self._items.values()):
            if item.id == ROOT_ID:
                continue
            parent = self._items.get(item.parent)
            if parent is None or not parent.is_folder:
                self._items[item.id] = replace(item, parent=ROOT_ID)
        for item_id in sorted(self._items):
            chain: list[str] = []
            current = item_id
            while current != ROOT_ID and current not in chain:
                chain.append(current)
                current = self._items[current].parent
            if current != ROOT_ID:
                first = min(chain[chain.index(current) :])
                self._items[first] = replace(self._items[first], parent=ROOT_ID)
