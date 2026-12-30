"""What the full screen interface shows: the column of the folders and the favourites beside it. Without Kodi."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum

from resources.lib.favmanager.model.item import ROOT_ID, Item
from resources.lib.favmanager.model.library import Library, name_key


class Place(Enum):
    """What can be shown beside the column. ``NEW_FOLDER`` is only a row of the column, a command."""

    FOLDER = "folder"
    NEW_FOLDER = "new-folder"
    KODI = "kodi"
    TRASH = "trash"
    SEARCH = "search"


@dataclass(frozen=True)
class Row:
    """A row of the column.

    ``folder_id`` and ``level``, 0 for the first folders, belong to a folder. ``count`` is the number of favourites in it
    and below it, or of items in the trash. ``is_open`` is None for a folder without subfolders.
    """

    place: Place
    folder_id: str = ""
    level: int = 0
    count: int = 0
    is_open: bool | None = None


class Shelf:
    """The state of the interface.

    Attributes:
        library: The library shown.
        place: What is shown beside the column.
        folder_id: The folder shown, or the last one shown before another place. The new folders are created in it.
        text: The text searched last.
    """

    def __init__(self, library: Library) -> None:
        """Show the first folder with favourites, the main one if there are none.

        Args:
            library: The library.
        """
        self.place = Place.FOLDER
        self.folder_id = ROOT_ID
        self.text = ""
        self._before_search = Place.FOLDER
        self._open: set[str] = set()
        self._set_library(library)
        ids = [ROOT_ID, *(folder.id for folder in library.folders())]
        self.go_to(next((folder_id for folder_id in ids if self._own[folder_id]), ROOT_ID))

    def replace(self, library: Library) -> None:
        """Show a newer library. A folder that is no longer there gives its place to the one that contained it."""
        chain = self.library.chain(self.folder_id)
        self._set_library(library)
        self.folder_id = next(folder.id for folder in chain if library.contains(folder.id) and library.is_shown(folder.id))
        self._open_above(self.folder_id)

    def rows(self) -> list[Row]:
        """Return the column: the main folder, the others with the content of the open ones, then the commands."""
        return [
            Row(Place.FOLDER, ROOT_ID, count=self._own[ROOT_ID]),
            *self._rows_in(ROOT_ID, 0),
            Row(Place.NEW_FOLDER),
            Row(Place.KODI),
            Row(Place.TRASH, count=len(self.library.trash())),
        ]

    def show(self, row: Row) -> bool:
        """Show what a row is for: the last folder for the command that creates one inside it.

        Args:
            row: The row.

        Returns:
            False when it was already shown.
        """
        before = self.place, self.folder_id
        self.place = Place.FOLDER if row.place is Place.NEW_FOLDER else row.place
        self.folder_id = row.folder_id or self.folder_id
        return (self.place, self.folder_id) != before

    def go_to(self, folder_id: str) -> None:
        """Show a folder, and open those that contain it."""
        self.place = Place.FOLDER
        self.folder_id = folder_id
        self._open_above(folder_id)

    def toggle(self, folder_id: str) -> None:
        """Open a folder of the column, or close it."""
        self._open ^= {folder_id}

    def search(self, text: str) -> None:
        """Show the favourites whose name contains a text."""
        self._before_search = self.column_place
        self.place = Place.SEARCH
        self.text = text

    def end_search(self) -> None:
        """Show again what was shown before the search."""
        self.place = self._before_search

    @property
    def column_place(self) -> Place:
        """What the selected row of the column is for: during a search, the one that was shown before."""
        return self._before_search if self.place is Place.SEARCH else self.place

    def favourites(self) -> list[Item]:
        """Return the favourites of the folder shown, or those found, none in the other places."""
        if self.place is Place.FOLDER:
            return [item for item in self.library.shown_children(self.folder_id) if not item.is_folder]
        if self.place is Place.SEARCH:
            wanted = name_key(self.text)
            found = [item for item in self.library.items() if not item.is_folder and wanted in name_key(item.name) and self.library.is_shown(item.id)]
            return sorted(found, key=lambda item: (name_key(item.name), item.id))
        return []

    def has_subfolders(self, folder_id: str) -> bool:
        """Tell whether a folder contains other folders to show."""
        return folder_id in self._parents

    def path(self, folder_id: str) -> list[Item]:
        """Return the folders from the first one below the main folder down to a folder."""
        return self.library.path(folder_id)

    def _open_above(self, folder_id: str) -> None:
        """Open the folders that contain a folder, so that the column has its row."""
        self._open.update(folder.id for folder in self.library.chain(folder_id)[1:])

    def _set_library(self, library: Library) -> None:
        """Keep a library and what the rows need of it, read once."""
        self.library = library
        # Folders with subfolders, and favourites of each folder: only its own ones, and also those below it.
        self._parents: set[str] = set()
        self._own: Counter[str] = Counter()
        self._all: Counter[str] = Counter()
        for item in library.items():
            if item.id == ROOT_ID or not library.is_shown(item.id):
                continue
            if item.is_folder:
                self._parents.add(item.parent)
            else:
                self._own[item.parent] += 1
                self._all.update(folder.id for folder in library.chain(item.id)[1:])

    def _rows_in(self, folder_id: str, level: int) -> list[Row]:
        """Return the rows of the subfolders of a folder, each open one followed by its own subfolders."""
        result = []
        for folder in self.library.shown_children(folder_id):
            if folder.is_folder:
                is_open = folder.id in self._open if self.has_subfolders(folder.id) else None
                result.append(Row(Place.FOLDER, folder.id, level, self._all[folder.id], is_open))
                if is_open:
                    result.extend(self._rows_in(folder.id, level + 1))
        return result
