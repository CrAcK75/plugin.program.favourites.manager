"""Commands of the context menu that change folders and favourites.

The answers of the user are always collected before the library is opened for changes.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from resources.lib.favmanager.features.folder_picker import choose_folder
from resources.lib.favmanager.kodi import addon, dialogs, strings, windows
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ContentMode, SortMode
from resources.lib.favmanager.model.library import Library

_SORT_MODES = ((SortMode.MANUAL, strings.SORT_MANUAL), (SortMode.NAME, strings.SORT_BY_NAME))
_CONTENT_MODES = (
    (ContentMode.AUTO, strings.CONTENT_AUTO),
    (ContentMode.MOVIES, strings.CONTENT_MOVIES),
    (ContentMode.SERIES, strings.CONTENT_SERIES),
    (ContentMode.MIXED, strings.CONTENT_MIXED),
)


def refresh() -> None:
    """Reload the list shown by Kodi; the full screen interface reads the library again by itself."""
    if not windows.is_interface_shown():
        windows.refresh_page()


def new_folder(request: Request, item_id: str) -> None:
    """Create a folder inside a folder."""
    name = dialogs.ask_text(addon.get_string(strings.FOLDER_NAME))
    if not name:
        return
    with library_store().edit() as library:
        library.add_folder(item_id, name)
    refresh()


def rename(request: Request, item_id: str) -> None:
    """Change the name of an item."""
    item = library_store().load().get(item_id)
    heading = addon.get_string(strings.FOLDER_NAME if item.is_folder else strings.FAVOURITE_NAME)
    name = dialogs.ask_text(heading, item.name)
    if not name or name == item.name:
        return
    with library_store().edit() as library:
        library.update(item_id, name=name)
    refresh()


def move(request: Request, item_id: str) -> None:
    """Move an item to a chosen folder."""
    library = library_store().load()
    item = library.get(item_id)
    target = choose_folder(library_store(), _own_folders(library, item_id))
    if not target or target == item.parent:
        return
    with library_store().edit() as edited:
        edited.move(item_id, target)
    refresh()


def copy(request: Request, item_id: str) -> None:
    """Copy an item to a chosen folder."""
    target = choose_folder(library_store(), _own_folders(library_store().load(), item_id))
    if not target:
        return
    with library_store().edit() as library:
        library.copy(item_id, target)
    refresh()


def move_up(request: Request, item_id: str) -> None:
    """Move an item one place up."""
    _step(item_id, -1)


def move_down(request: Request, item_id: str) -> None:
    """Move an item one place down."""
    _step(item_id, 1)


def change_position(request: Request, item_id: str) -> None:
    """Place an item before a chosen sibling or at the end."""
    library = library_store().load()
    moved = library.get(item_id)
    same_kind = windows.is_interface_shown()
    siblings = sorted(
        (item for item in library.shown_children(moved.parent) if item.id != item_id and (not same_kind or item.is_folder == moved.is_folder)),
        key=lambda item: (item.position, item.id),
    )
    labels = [*(item.name for item in siblings), addon.get_string(strings.PLACE_AT_END)]
    index = dialogs.choose(addon.get_string(strings.PLACE_BEFORE), labels)
    if index < 0:
        return
    sibling_id = siblings[index].id if index < len(siblings) else ""
    with library_store().edit() as edited:
        changed = edited.get(item_id) != edited.place_before(item_id, sibling_id)
    if changed:
        refresh()


def change_sort(request: Request, item_id: str) -> None:
    """Choose the order of the content of a folder."""
    _choose_mode(item_id, "sort", strings.CHANGE_SORT, _SORT_MODES)


def change_content(request: Request, item_id: str) -> None:
    """Choose what a folder contains, on which the views of its page depend."""
    _choose_mode(item_id, "content", strings.CHANGE_CONTENT, _CONTENT_MODES)


def delete(request: Request, item_id: str) -> None:
    """Move an item to the trash after a confirmation."""
    library = library_store().load()
    item = library.get(item_id)
    count = len(library.descendants(item_id))
    question = addon.get_string(strings.CONFIRM_DELETE_FOLDER).format(item.name, count) if count else addon.get_string(strings.CONFIRM_DELETE).format(item.name)
    if not dialogs.confirm(question):
        return
    with library_store().edit() as edited:
        edited.delete(item_id)
    refresh()


def delete_many(request: Request, item_id: str) -> None:
    """Ask which items of a folder to delete, then delete them after a confirmation."""
    library = library_store().load()
    items = library.shown_children(item_id)
    chosen = dialogs.choose_many(addon.get_string(strings.DELETE_MANY), [item.name for item in items])
    if not chosen:
        return
    wanted = [items[index].id for index in chosen]
    count = sum(1 + len(library.descendants(wanted_id)) for wanted_id in wanted)
    if not dialogs.confirm(addon.get_string(strings.CONFIRM_DELETE_MANY).format(count)):
        return
    with library_store().edit() as edited:
        for item in edited.children(item_id):
            if item.id in wanted:
                edited.delete(item.id)
    refresh()


def _choose_mode(item_id: str, field: str, heading: int, modes: Sequence[tuple[Enum, int]]) -> None:
    """Ask for the new value of a field of a folder and save it.

    Args:
        item_id: Id of the folder.
        field: Name of the field.
        heading: Id of the title of the list.
        modes: The values, each one with the id of its name.
    """
    values = [value for value, _ in modes]
    current = values.index(getattr(library_store().load().get(item_id), field))
    index = dialogs.choose(addon.get_string(heading), [addon.get_string(name) for _, name in modes], current)
    if index < 0 or index == current:
        return
    with library_store().edit() as library:
        library.update(item_id, **{field: values[index]})
    refresh()


def _own_folders(library: Library, item_id: str) -> set[str]:
    """Return the ids that an item cannot be placed in: itself and its subfolders, for a folder."""
    if not library.get(item_id).is_folder:
        return set()
    return {item_id, *(item.id for item in library.descendants(item_id) if item.is_folder)}


def _step(item_id: str, offset: int) -> None:
    """Move an item by one place and refresh if it moved.

    The full screen interface shows the folders apart from the favourites: a place between the others would not be seen.
    """
    same_kind = windows.is_interface_shown()
    with library_store().edit() as library:
        changed = library.step(item_id, offset, same_kind)
    if changed:
        refresh()
