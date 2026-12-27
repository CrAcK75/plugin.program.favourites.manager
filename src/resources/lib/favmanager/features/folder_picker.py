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


def _folders(library: Library, excluded: Collection[str]) -> tuple[list[str], list[str]]:
    """Return the ids and the labels of the folders that can be chosen, the root first."""
    ids = [ROOT_ID]
    labels = [addon.ADDON_NAME]
    for folder in library.folders():
        if folder.id not in excluded:
            ids.append(folder.id)
            labels.append(" / ".join(item.name for item in library.path(folder.id)))
    return ids, labels
