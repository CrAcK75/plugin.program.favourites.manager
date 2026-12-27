"""Choice of a folder of the library, with the possibility to create one."""

from __future__ import annotations

from collections.abc import Collection

from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.library_store import LibraryStore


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


def choose_in_section(store: LibraryStore, section_id: str) -> str:
    """Return the folder that receives a favourite of an addon, asking only when there is a choice.

    Args:
        store: The store of the library.
        section_id: Id of the section of the addon, which may not exist.

    Returns:
        The id of the section, of one of its subfolders or of any other folder chosen by the user; empty when cancelled.
    """
    library = store.load()
    if not library.contains(section_id) or not library.is_shown(section_id):
        return section_id
    folders = [item for item in library.descendants(section_id) if item.is_folder and library.is_shown(item.id)]
    if not folders:
        return section_id
    depth = len(library.path(section_id)) - 1
    choices = [library.get(section_id), *folders]
    labels = [" / ".join(item.name for item in library.path(folder.id)[depth:]) for folder in choices]
    index = dialogs.choose(addon.get_string(strings.CHOOSE_FOLDER), [*labels, addon.get_string(strings.OTHER_FOLDER)])
    if index < 0:
        return ""
    return choices[index].id if index < len(choices) else choose_folder(store)


def _folders(library: Library, excluded: Collection[str]) -> tuple[list[str], list[str]]:
    """Return the ids and the labels of the folders that can be chosen, the root first."""
    ids = [ROOT_ID]
    labels = [addon.ADDON_NAME]
    for folder in library.folders():
        if folder.id not in excluded:
            ids.append(folder.id)
            labels.append(" / ".join(item.name for item in library.path(folder.id)))
    return ids, labels
