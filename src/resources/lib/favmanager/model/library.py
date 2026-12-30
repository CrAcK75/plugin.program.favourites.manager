"""The library: a flat set of folders and favourites linked by their ``parent``.

An item is in the trash when it, or a folder above it, is ``deleted``; it is shown when neither it nor a folder above it
is ``deleted`` or ``hidden``. Except where stated, the methods ignore the trash: an item inside it is not found.
"""

from __future__ import annotations

import re
import time
import unicodedata
import uuid
from collections.abc import Iterable, Mapping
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


def deleted_at(item: Item) -> int:
    """Return when an item went into the trash, in UTC milliseconds; 0 when it is not known."""
    return item.stamps.get("deleted", 0)


def _advanced(stamps: Mapping[str, int], names: Iterable[str], now: int) -> dict[str, int]:
    """Return some stamps with the given names changed now.

    A stamp always grows, even on a device whose clock is late: the last change of a field has the highest one.
    """
    return {**stamps, **{name: max(now, stamps.get(name, 0) + 1) for name in names}}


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
    changed = [name for name in VALUE_FIELDS if getattr(item, name) != getattr(base, name)]
    if item.id != ROOT_ID and (base is _DEFAULTS or (item.parent, item.position) != (base.parent, base.position)):
        changed.append(PLACE)
    return replace(item, stamps=_advanced(base.stamps, changed, now))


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
        """Return every item, root and trash included, ordered by id."""
        return [self._items[item_id] for item_id in sorted(self._items)]

    def contains(self, item_id: str) -> bool:
        """Tell whether an item exists, even in the trash."""
        return item_id in self._items

    def get(self, item_id: str) -> Item:
        """Return an item.

        Args:
            item_id: Id of the item.

        Returns:
            The item.

        Raises:
            AddonError: ``ITEM_NOT_FOUND`` if the id is unknown or in the trash.
        """
        if self.is_trashed(item_id):
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id)
        return self._items[item_id]

    def chain(self, item_id: str) -> list[Item]:
        """Return an item and the folders above it, root included, even in the trash.

        Raises:
            AddonError: ``ITEM_NOT_FOUND`` if the id is unknown.
        """
        if item_id not in self._items:
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id)
        result = [self._items[item_id]]
        while result[-1].id != ROOT_ID:
            result.append(self._items[result[-1].parent])
        return result

    def is_trashed(self, item_id: str) -> bool:
        """Tell whether an item is in the trash, raising ``ITEM_NOT_FOUND`` for an unknown id."""
        return any(item.deleted for item in self.chain(item_id))

    def is_shown(self, item_id: str) -> bool:
        """Tell whether an item is neither hidden nor in the trash, raising ``ITEM_NOT_FOUND`` for an unknown id."""
        return not any(item.deleted or item.hidden for item in self.chain(item_id))

    def children(self, folder_id: str) -> list[Item]:
        """Return the content of a folder in its sort order.

        Args:
            folder_id: Id of the folder.

        Returns:
            The direct children, hidden ones included.
        """
        folder = self._folder(folder_id)
        children = [item for item in self._members(folder_id) if not item.deleted]
        if folder.sort is SortMode.NAME:
            return sorted(children, key=lambda item: (not item.is_folder, name_key(item.name), item.id))
        return sorted(children, key=_manual_key)

    def shown_children(self, folder_id: str) -> list[Item]:
        """Return the children to show, in the sort order of the folder: none when the folder itself is not shown."""
        children = self.children(folder_id)
        return [item for item in children if not item.hidden] if self.is_shown(folder_id) else []

    def descendants(self, item_id: str) -> list[Item]:
        """Return everything below an item, hidden items included, every folder before its content.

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
        """Return every shown folder but the root, depth first in the order of the folders."""
        return [item for item in self.descendants(ROOT_ID) if item.is_folder and self.is_shown(item.id)]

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

    def ensure_folder(self, item_id: str, name: str, icon: str = "", parent: str = ROOT_ID) -> Item:
        """Return a folder with a known id ready to receive a favourite: created if missing, and shown.

        A folder that comes back from the trash is empty: its content stays there. A folder inside another one that is
        hidden or in the trash moves to ``parent``.

        Args:
            item_id: Id of the folder: a section, or a folder proposed by an addon.
            name: Name of a new folder.
            icon: Icon of a new folder.
            parent: The shown folder that receives a new folder.

        Returns:
            The stored folder.
        """
        if not self.contains(item_id):
            return self.add(Item(item_id, Kind.FOLDER, parent=parent, name=name, icon=icon))
        stays = self.is_shown(self._items[item_id].parent)
        if self.is_trashed(item_id):
            now = self._clock()
            for member in self._members(item_id):
                if not member.deleted:
                    self._store(member, {"deleted": True}, now, "deleted")
            self.restore(item_id)
        self.update(item_id, hidden=False)
        return self.get(item_id) if stays else self.move(item_id, parent)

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

    def step(self, item_id: str, offset: int, same_kind: bool = False) -> bool:
        """Move an item by one place among the shown items, in the manual order.

        Args:
            item_id: Id of the item.
            offset: -1 to move it up, 1 to move it down.
            same_kind: True to go past the folders with a favourite, and past the favourites with a folder.

        Returns:
            False if the item is already at that edge.
        """
        moved = self.get(item_id)
        siblings = [item for item in self._manual_order(moved.parent) if not same_kind or item.is_folder == moved.is_folder]
        ids = [item.id for item in siblings if item.id == item_id or not (item.hidden or item.deleted)]
        index = ids.index(item_id)
        if not 0 <= index + offset < len(ids):
            return False
        before = index - 1 if offset < 0 else index + 2
        self.place_before(item_id, ids[before] if before < len(ids) else "")
        return True

    def delete(self, item_id: str) -> int:
        """Put an item, with all its content, into the trash.

        Args:
            item_id: Id of the item.

        Returns:
            How many items are no longer in the folders.

        Raises:
            AddonError: ``INVALID_MOVE`` for the root.
        """
        count = 1 + len(self.descendants(item_id))
        if item_id == ROOT_ID:
            raise AddonError(ErrorCode.INVALID_MOVE, item_id)
        self.update(item_id, deleted=True)
        return count

    def trash(self) -> list[Item]:
        """Return the items deleted by the user, the last ones first. The content of a deleted folder is not listed."""
        deleted = [item for item in self._items.values() if item.deleted]
        return sorted(deleted, key=lambda item: (-deleted_at(item), name_key(item.name), item.id))

    def restore(self, item_id: str) -> Item:
        """Take an item out of the trash, with its content.

        Args:
            item_id: Id of the item. If its folder is still in the trash, the item goes to the end of the root.

        Returns:
            The stored item.

        Raises:
            AddonError: ``ITEM_NOT_FOUND`` if the id is unknown.
        """
        now = self._clock()
        item = self.chain(item_id)[0]
        if item.deleted:
            item = self._store(item, {"deleted": False}, now, "deleted")
        if self.is_trashed(item_id):
            item = self._store(item, {"parent": ROOT_ID, "position": self._end_position(ROOT_ID)}, now, PLACE)
        return item

    def purge(self, item_ids: Iterable[str]) -> None:
        """Remove for good some items of the trash with everything below them. The other ids are ignored."""
        doomed = [item_id for item_id in item_ids if self.contains(item_id) and self.is_trashed(item_id)]
        while doomed:
            item_id = doomed.pop()
            doomed.extend(item.id for item in self._members(item_id))
            self._items.pop(item_id, None)

    def replace_all(self, items: Iterable[Item]) -> None:
        """Make the content equal to other items, stamping now only the fields that really change.

        Args:
            items: The new content. Items that cannot be reached from the root are moved under it.
        """
        now = self._clock()
        current = self._items
        self._items = {item.id: _restamped(current.get(item.id), item, now) for item in Library(items).items()}

    def adopt(self, items: Iterable[Item]) -> None:
        """Make the content equal to other items, stamps included: the result of a synchronization.

        Args:
            items: The new content. Items that cannot be reached from the root are moved under it.
        """
        self._items = {item.id: item for item in Library(items).items()}

    def add_missing(self, items: Iterable[Item]) -> int:
        """Add the items that are not present and take out of the trash those that are there; the others do not change.

        Args:
            items: The items; those in their own trash are ignored. The ones that cannot be reached from the root are
                added under it.

        Returns:
            How many items were added or restored.
        """
        wanted = Library(items).descendants(ROOT_ID)
        missing = [item for item in wanted if not self.contains(item.id) or self.is_trashed(item.id)]
        for item in missing:
            if not self.contains(item.id):
                self.add(replace(item, stamps={}))
            elif self.is_trashed(item.id):
                self.restore(item.id)
        return len(missing)

    def _folder(self, folder_id: str) -> Item:
        """Return a folder, raising ``ITEM_NOT_FOUND`` for unknown ids and favourites."""
        folder = self.get(folder_id)
        if not folder.is_folder:
            raise AddonError(ErrorCode.ITEM_NOT_FOUND, folder_id)
        return folder

    def _members(self, folder_id: str) -> list[Item]:
        """Return the direct children of a folder, hidden and deleted ones included, unordered."""
        return [item for item in self._items.values() if item.parent == folder_id]

    def _manual_order(self, folder_id: str) -> list[Item]:
        """Return the members of a folder in the manual order, whatever its sort mode."""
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
        result = replace(item, stamps=_advanced(item.stamps, stamped, now), **changes)  # type: ignore[arg-type]
        self._items[result.id] = result
        return result

    def _spread(self, ordered: list[Item], now: int) -> None:
        """Give evenly spaced positions to the items of a folder, stamping those that change."""
        for item, position in zip(ordered, spread_keys(len(ordered))):
            if item.position != position:
                self._store(item, {"position": position}, now, PLACE)

    def _repair(self) -> None:
        """Move under the root the items that cannot be reached from it, without touching the stamps.

        The root is always shown.
        """
        self._items[ROOT_ID] = replace(self._items[ROOT_ID], hidden=False, deleted=False)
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
