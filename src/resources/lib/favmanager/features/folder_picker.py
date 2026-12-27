"""Choice of a folder of the library, with the possibility to create one."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from resources.lib.favmanager.formats.proposed_folders import ProposedFolder
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.model.item import ROOT_ID, Item
from resources.lib.favmanager.model.library import Library, name_key
from resources.lib.favmanager.model.section import proposed_folder_id
from resources.lib.favmanager.storage.library_store import LibraryStore


@dataclass(frozen=True)
class Place:
    """A folder that can receive a favourite.

    One with a ``parent`` is only described: who saves the favourite creates it there, with ``label`` as its name and
    ``folder_id`` as its id, or a random one when it is empty.
    """

    folder_id: str
    label: str
    parent: str = ""


def choose_folder(store: LibraryStore, excluded: Collection[str] = ()) -> str:
    """Ask the user for a folder.

    Args:
        store: The store of the library.
        excluded: Ids of the folders that cannot be chosen.

    Returns:
        The id of the chosen or new folder, empty when cancelled.
    """
    library = store.load()
    ids, labels = _folders(library, excluded)
    index = dialogs.choose(addon.get_string(strings.CHOOSE_FOLDER), [*labels, addon.get_string(strings.NEW_FOLDER)])
    if index < 0:
        return ""
    if index < len(ids):
        return ids[index]
    name = dialogs.ask_text(addon.get_string(strings.FOLDER_NAME))
    if not name:
        return ""
    parent = dialogs.choose(addon.get_string(strings.CHOOSE_FOLDER), labels)
    if parent < 0:
        return ""
    with store.edit() as edited:
        return edited.add_folder(ids[parent], name).id


def choose_in_section(
    library: Library, section_id: str, section_name: str, proposed: Sequence[ProposedFolder] = ()
) -> Place | None:
    """Ask where to put a favourite of an addon: in its section or in a folder below it. Nothing is created.

    Args:
        library: The library, only read.
        section_id: Id of the section of the addon, which may not exist.
        section_name: Name of a section that does not exist.
        proposed: The folders proposed by the addon, the recommended one first.

    Returns:
        The chosen place, None when cancelled.
    """
    exists = library.contains(section_id)
    place = Place(section_id, library.chain(section_id)[0].name if exists else section_name)
    heading = place.label
    subfolders = _subfolders(library, section_id)
    places = _unique([*_proposed_places(library, section_id, subfolders, proposed), *_places(subfolders)])
    selected = 0 if proposed else -1
    while True:
        labels = [entry.label for entry in places]
        commands = [addon.get_string(strings.NEW_FOLDER), addon.get_string(strings.SAVE_HERE)]
        index = dialogs.choose(heading, [*labels, *commands], selected)
        if index < 0:
            return None
        if index > len(places):
            return place
        if index == len(places):
            return _new_place(place.folder_id, places)
        place = places[index]
        subfolders = [] if place.parent else _subfolders(library, place.folder_id)
        if not subfolders:
            return place
        heading = _path_label(library, place.folder_id)
        places, selected = _unique(_places(subfolders)), -1


def _new_place(parent: str, places: Iterable[Place]) -> Place | None:
    """Ask the name of a new folder.

    Args:
        parent: The folder that receives the new one.
        places: The places already offered there: one with the same name is used instead of a double.

    Returns:
        The place, None when cancelled.
    """
    name = dialogs.ask_text(addon.get_string(strings.FOLDER_NAME))
    if not name:
        return None
    same = (place for place in places if name_key(place.label) == name_key(name))
    return next(same, Place("", name, parent))


def _proposed_places(
    library: Library, section_id: str, subfolders: Sequence[Item], proposed: Iterable[ProposedFolder]
) -> list[Place]:
    """Return the places of the folders proposed by an addon.

    A folder that is shown is used where the user put it. Otherwise a subfolder of the section with the same name takes
    its place, and without one the folder will be created, or shown again, in the section.
    """
    children = {item.id for item in subfolders}
    names = {name_key(item.name): item for item in reversed(subfolders)}
    result = []
    for folder in proposed:
        item_id = proposed_folder_id(section_id, folder.key)
        name = library.chain(item_id)[0].name if library.contains(item_id) else folder.name
        if item_id in children:
            result.append(Place(item_id, name))
        elif library.contains(item_id) and library.is_shown(item_id):
            result.append(Place(item_id, _path_label(library, item_id)))
        elif name_key(name) in names:
            result.extend(_places([names[name_key(name)]]))
        else:
            result.append(Place(item_id, name, section_id))
    return result


def _subfolders(library: Library, folder_id: str) -> list[Item]:
    """Return the folders to offer inside another one, which may be hidden, missing or in the trash."""
    if not library.contains(folder_id) or library.is_trashed(folder_id):
        return []
    return [item for item in library.children(folder_id) if item.is_folder and not item.hidden]


def _places(folders: Iterable[Item]) -> list[Place]:
    """Return the places of some existing folders."""
    return [Place(folder.id, folder.name) for folder in folders]


def _unique(places: Iterable[Place]) -> list[Place]:
    """Return the places without those that the user could not tell from a previous one."""
    ids: set[str] = set()
    labels: set[str] = set()
    result = []
    for place in places:
        if place.folder_id not in ids and place.label not in labels:
            result.append(place)
        ids.add(place.folder_id)
        labels.add(place.label)
    return result


def _path_label(library: Library, folder_id: str) -> str:
    """Return the names of a folder and of those above it."""
    return " / ".join(item.name for item in library.path(folder_id))


def _folders(library: Library, excluded: Collection[str]) -> tuple[list[str], list[str]]:
    """Return the ids and the labels of the folders that can be chosen, the root first."""
    ids = [ROOT_ID]
    labels = [addon.ADDON_NAME]
    for folder in library.folders():
        if folder.id not in excluded:
            ids.append(folder.id)
            labels.append(_path_label(library, folder.id))
    return ids, labels
