"""The full screen interface: the folders in a column, their favourites beside it and the card of the selected one.

Kodi calls the methods of the window one at a time, in the thread that shows it. The commands are the routes of the
classic pages, run here: their dialogs open over the window, which then reads the library again.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Callable, NamedTuple, cast

import xbmc
import xbmcgui

from resources.lib.favmanager.features import browse, kodi_page, trash
from resources.lib.favmanager.kodi import addon, dialogs, icons, strings, windows
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.listing import ListEntry
from resources.lib.favmanager.kodi.router import url_for
from resources.lib.favmanager.model.item import ROOT_ID, Item, MediaKind
from resources.lib.favmanager.model.page_content import page_content
from resources.lib.favmanager.window.shelf import Place, Row, Shelf

WINDOW_FILE = "WindowLibrary.xml"
# Ids of the controls in WindowLibrary.xml.
SEARCH_BUTTON = 101
SETTINGS_BUTTON = 102
ROWS_LIST = 201
ENTRIES_PANEL = 202
# Properties of the window: the path of what is shown, and how many favourites it has or why there are none.
HEADING_PROPERTY = "heading"
MESSAGE_PROPERTY = "message"
# Properties of the rows of both lists: the number of the filling with the position, see ``_selected_position``.
ROW_PROPERTY = "row"
COUNT_PROPERTY = "count"
DETAILS_PROPERTY = "details"
FOLDER_PROPERTY = "folder"
PLOT_PROPERTY = "plot"
PATH_SEPARATOR = " / "
DETAILS_SEPARATOR = " - "
INDENTATION = "      "
# A folder deeper than this is written as those at this level: its name needs the room.
MAX_INDENTED_LEVEL = 4
# A click that arrives this soon after a command was given while Kodi was still opening its dialog, as OK pressed twice.
LATE_CLICK_SECONDS = 0.3
# Actions of a click, which Kodi tells after ``onClick`` for the same press.
CLICK_ACTION_IDS = (xbmcgui.ACTION_SELECT_ITEM, xbmcgui.ACTION_MOUSE_LEFT_CLICK)
_ICONS = {Place.NEW_FOLDER: icons.NEW_FOLDER, Place.KODI: icons.KODI_FAVOURITES, Place.TRASH: icons.TRASH}
_NAMES = {Place.NEW_FOLDER: strings.NEW_FOLDER, Place.KODI: strings.KODI_FAVOURITES, Place.TRASH: strings.TRASH}
_EMPTY = {Place.FOLDER: strings.FOLDER_IS_EMPTY, Place.KODI: strings.NO_KODI_FAVOURITES, Place.TRASH: strings.TRASH_IS_EMPTY, Place.SEARCH: strings.NOTHING_FOUND}
_KINDS = {MediaKind.MOVIE: strings.MOVIE, MediaKind.SERIES: strings.SERIES}


class Commands(NamedTuple):
    """What the interface asks to ``main.py``, which shows the expected failures.

    ``run`` serves a URL of the addon, ``guard`` calls a function; both tell the failure to the user, and ``guard``
    returns False after one.
    """

    run: Callable[[str], None]
    guard: Callable[[Callable[[], None]], bool]


class SettingsMonitor(xbmc.Monitor):
    """Tells the interface when the user changes the settings of the addon, wherever they were opened from."""

    def __init__(self, notify: Callable[[], None]) -> None:
        super().__init__()
        self._notify = notify

    def onSettingsChanged(self) -> None:  # noqa: N802 - Kodi API
        """Pass the change on."""
        self._notify()


class LibraryWindow(xbmcgui.WindowXML):
    """Window with the search, the settings, the column of the folders, the favourites and a card; its look is in WindowLibrary.xml."""

    def show_library(self, shelf: Shelf, fingerprint: tuple[int, int], commands: Commands) -> bool:
        """Show the library until the user leaves the window or turns the interface off.

        Args:
            shelf: What to show first.
            fingerprint: The fingerprint of its library, taken before reading it.
            commands: How to run what the user asks.

        Returns:
            True when the user turned the interface off.
        """
        self.commands = commands
        self.opener = windows.Opener()
        self.selected = ROWS_LIST
        self.command_ended_at = float("-inf")
        self.fingerprint = fingerprint
        self.shelf = shelf
        self.rows: list[Row] = []
        self.entries: list[ListEntry] = []
        # Selected position of each list, and number of its last filling.
        self.positions = {ROWS_LIST: 0, ENTRIES_PANEL: 0}
        self.fillings = {ROWS_LIST: 0, ENTRIES_PANEL: 0}
        self.was_enabled = addon.window_enabled()
        self.is_turned_off = False
        monitor = SettingsMonitor(self.follow_settings)
        try:
            self.doModal()
        finally:
            del monitor
            windows.forget_interface()
        return self.is_turned_off

    def follow_settings(self) -> None:
        """Close the window when the user has turned the interface off."""
        is_enabled = addon.window_enabled()
        if self.was_enabled and not is_enabled:
            self.is_turned_off = True
            self.close()
        self.was_enabled = is_enabled

    def onInit(self) -> None:  # noqa: N802 - Kodi API
        """Fill the window. Kodi calls this at the opening, at every return and when it loads the skin again."""
        windows.note_interface(self)
        self.opener.forget()
        self._refresh()

    def onClick(self, control_id: int) -> None:  # noqa: N802 - Kodi API
        """Do what the clicked control is for, unless the click is the second of two quick ones.

        Args:
            control_id: Id of the control.
        """
        if self.opener.is_opening() or time.monotonic() - self.command_ended_at < LATE_CLICK_SECONDS or not windows.is_interface_shown():
            return
        self.selected = control_id
        if control_id == SEARCH_BUTTON:
            self._search()
        elif control_id == SETTINGS_BUTTON:
            addon.open_settings()
            self.command_ended_at = time.monotonic()
        elif control_id == ROWS_LIST:
            self._follow_row()
            self._click_row(self.rows[self._selected_position(ROWS_LIST)])
        elif self.entries:
            self._click_entry(self.entries[self._selected_position(ENTRIES_PANEL)])

    def onAction(self, action: xbmcgui.Action) -> None:  # noqa: N802 - Kodi API
        """Go back, open the context menu or follow the selection.

        Args:
            action: The Kodi action.
        """
        if action.getId() in CLICK_ACTION_IDS or not windows.is_interface_shown():
            return
        self.selected = self.getFocusId() or self.selected
        if action.getId() == xbmcgui.ACTION_MOUSE_MOVE:
            self._follow_mouse()
            return
        if action.getId() in windows.CLOSE_ACTION_IDS:
            self._go_back()
            return
        if self.selected == ROWS_LIST:
            self._follow_row()
        elif self.selected == ENTRIES_PANEL and self.entries:
            # Known also when Kodi loads the skin again, which empties the list.
            self._selected_position(ENTRIES_PANEL)
        if action.getId() == xbmcgui.ACTION_CONTEXT_MENU:
            self._open_menu()
        elif library_store().fingerprint() != self.fingerprint:
            # Changed by the synchronization or by another page.
            self._refresh()

    def _go_back(self) -> None:
        """End the search, or close the window."""
        if self.shelf.place is not Place.SEARCH:
            self.close()
            return
        self.shelf.end_search()
        self._show_place()
        self._select(ROWS_LIST)

    def _follow_row(self) -> None:
        """Show the content of the row selected in the column."""
        if self.shelf.show(self.rows[self._selected_position(ROWS_LIST)]):
            self._show_place()

    def _follow_mouse(self) -> None:
        """Leave what is shown as it is: on its way to the favourites the mouse selects the rows that it goes over.

        Once it has left the column, the row of what is shown is selected again.
        """
        if self.selected != ROWS_LIST and self._selected_position(ROWS_LIST) != self._shown_position():
            self._fill_rows()

    def _click_row(self, row: Row) -> None:
        """Create a folder, open or close one with subfolders, or go to what the row shows."""
        if row.place is Place.NEW_FOLDER:
            self._create_folder()
        elif row.is_open is not None:
            self.shelf.toggle(row.folder_id)
            self._fill_rows()
        elif self.entries:
            self._select(ENTRIES_PANEL)
            # The second OK of two would open the first favourite.
            self.command_ended_at = time.monotonic()

    def _click_entry(self, entry: ListEntry) -> None:
        """Open a favourite, or ask what to do with an item of the trash."""
        if self.shelf.place is Place.TRASH:
            self._run(entry.url)
        else:
            self.opener.note()
            self.commands.run(entry.url)

    def _create_folder(self) -> None:
        """Create a folder in the one shown, then show it."""
        before = {folder.id for folder in self.shelf.library.folders()}
        self._run(url_for(f"/new/{self.shelf.folder_id}"))
        created = [folder.id for folder in self.shelf.library.folders() if folder.id not in before and folder.parent == self.shelf.folder_id]
        if created:
            self.shelf.go_to(created[0])
            self._fill_rows()
            self._show_place()

    def _search(self) -> None:
        """Ask the text to search and show the favourites found."""
        text = dialogs.ask_text(addon.get_string(strings.SEARCH), self.shelf.text)
        self.command_ended_at = time.monotonic()
        if text:
            self.shelf.search(text)
            self._show_place()
            if self.entries:
                self._select(ENTRIES_PANEL)

    def _open_menu(self) -> None:
        """Show the commands of the selected row or favourite, and run the chosen one."""
        menu: Sequence[tuple[str, str]] = ()
        if self.selected == ROWS_LIST:
            menu = self._row_menu(self.rows[self._selected_position(ROWS_LIST)])
        elif self.selected == ENTRIES_PANEL and self.entries:
            menu = self.entries[self._selected_position(ENTRIES_PANEL)].menu
        if not menu:
            return
        index = dialogs.context_menu([label for label, _ in menu])
        self.command_ended_at = time.monotonic()
        if index >= 0:
            self._run(menu[index][1])

    def _row_menu(self, row: Row) -> list[tuple[str, str]]:
        """Return the context menu of a row of the column, empty when it has none."""
        library = self.shelf.library
        if row.place is Place.TRASH and row.count:
            return [(entry.label, entry.url) for entry in trash.trash_commands()]
        if row.place is not Place.FOLDER:
            return []
        if row.folder_id == ROOT_ID:
            return browse.main_folder_menu(library)
        folder = library.get(row.folder_id)
        return browse.item_menu(folder, library.get(folder.parent))

    def _run(self, url: str) -> None:
        """Run a command of the addon, then show what it changed.

        Args:
            url: The URL of the command.
        """
        self.commands.run(url)
        self.command_ended_at = time.monotonic()
        self._refresh()

    def _refresh(self) -> None:
        """Read the library again and write everything, with the same selection when it is still there."""
        # Taken before reading: a change that arrives meanwhile is read at the next action.
        fingerprint = library_store().fingerprint()
        if fingerprint != self.fingerprint:
            self.commands.guard(lambda: self.shelf.replace(library_store().load()))
            self.fingerprint = fingerprint
        was_new_folder = bool(self.rows) and self.rows[self.positions[ROWS_LIST]].place is Place.NEW_FOLDER
        url = self.entries[self.positions[ENTRIES_PANEL]].url if self.entries else ""
        position = self.positions[ENTRIES_PANEL]
        self._fill_rows(was_new_folder)
        self._show_place(url, position)
        self._select(self.selected if self.entries or self.selected != ENTRIES_PANEL else ROWS_LIST)

    def _select(self, control_id: int) -> None:
        """Give the selection to a control.

        Args:
            control_id: Id of the control; a list must have some rows.
        """
        self.selected = control_id
        self.setFocusId(control_id)

    def _selected_position(self, list_id: int) -> int:
        """Return the selected position of a list that has some rows.

        Kodi shows a new filling a moment after it was asked, and under a dialog it tells nothing of this window: until its
        rows are those of the last filling, the position is the one asked with them.
        """
        filling, _, position = windows.row_property(list_id, ROW_PROPERTY).partition(".")
        if filling == str(self.fillings[list_id]):
            self.positions[list_id] = int(position)
        return self.positions[list_id]

    def _fill(self, list_id: int, items: list[xbmcgui.ListItem], position: int) -> None:
        """Replace the rows of a list and select one of them."""
        self.fillings[list_id] += 1
        self.positions[list_id] = position
        for index, item in enumerate(items):
            item.setProperty(ROW_PROPERTY, f"{self.fillings[list_id]}.{index}")
        # Never kept: Kodi destroys the controls when it loads the skin again.
        control = cast(xbmcgui.ControlList, self.getControl(list_id))
        control.reset()
        control.addItems([*items])
        if items:
            control.selectItem(position)

    def _fill_rows(self, is_new_folder: bool = False) -> None:
        """Write the column, with the row of what is shown selected.

        Args:
            is_new_folder: True to select the command that creates a folder, which has nothing of its own to show.
        """
        self.rows = self.shelf.rows()
        position = self.rows.index(Row(Place.NEW_FOLDER)) if is_new_folder else self._shown_position()
        self._fill(ROWS_LIST, [self._row_item(row) for row in self.rows], position)

    def _shown_position(self) -> int:
        """Return the position in the column of the row of what is shown."""
        place = self.shelf.column_place
        folder_id = self.shelf.folder_id if place is Place.FOLDER else ""
        return next(index for index, row in enumerate(self.rows) if (row.place, row.folder_id) == (place, folder_id))

    def _row_item(self, row: Row) -> xbmcgui.ListItem:
        """Return a row of the column as Kodi shows it."""
        if row.place is not Place.FOLDER:
            label, icon = addon.get_string(_NAMES[row.place]), _ICONS[row.place]
        elif row.folder_id == ROOT_ID:
            label, icon = addon.get_string(strings.NO_FOLDER), ""
        else:
            label = INDENTATION * min(row.level, MAX_INDENTED_LEVEL) + browse.item_label(self.shelf.library.get(row.folder_id))
            icon = {None: "", False: icons.CLOSED, True: icons.OPENED}[row.is_open]
        item = xbmcgui.ListItem(label, offscreen=True)
        item.setArt({"icon": icon})
        item.setProperty(COUNT_PROPERTY, str(row.count or ""))
        return item

    def _show_place(self, url: str = "", position: int = 0) -> None:
        """Write the favourites, the path and the message of what is shown.

        Args:
            url: URL of the favourite to select.
            position: Position to select when that favourite is not there.
        """
        items: list[xbmcgui.ListItem] = []
        self.entries = []
        is_read = self.commands.guard(lambda: items.extend(self._read_entries()))
        urls = [entry.url for entry in self.entries]
        self._fill(ENTRIES_PANEL, items, urls.index(url) if url in urls else max(min(position, len(urls) - 1), 0))
        self.setProperty(HEADING_PROPERTY, self._heading())
        self.setProperty(MESSAGE_PROPERTY, self._message() if is_read else "")

    def _read_entries(self) -> list[xbmcgui.ListItem]:
        """Read the entries of what is shown, and return them as Kodi shows them.

        Raises:
            AddonError: If the favourites of Kodi cannot be read.
        """
        place = self.shelf.place
        if place is Place.TRASH:
            self.entries = trash.trash_entries(self.shelf.library)
        elif place is Place.KODI:
            self.entries = kodi_page.kodi_entries()
        else:
            favourites = self.shelf.favourites()
            self.entries = self._favourite_entries(favourites)
            if place is Place.SEARCH:
                return [_entry_item(entry, self._path(item.parent)) for entry, item in zip(self.entries, favourites)]
        return [_entry_item(entry) for entry in self.entries]

    def _favourite_entries(self, favourites: list[Item]) -> list[ListEntry]:
        """Return the entries of some favourites, the same of the pages of their folders."""
        library = self.shelf.library
        images = image_store()
        folders = {item.parent: library.get(item.parent) for item in favourites}
        contents = {folder_id: page_content(folder, library.shown_children(folder_id)) for folder_id, folder in folders.items()}
        return [browse.item_entry(item, folders[item.parent], contents[item.parent], images, self.shelf.place is not Place.SEARCH) for item in favourites]

    def _path(self, folder_id: str) -> str:
        """Return the names of a folder and of those that contain it."""
        return PATH_SEPARATOR.join([addon.ADDON_NAME, *(folder.name for folder in self.shelf.path(folder_id))])

    def _heading(self) -> str:
        """Return the title of what is shown."""
        shelf = self.shelf
        if shelf.place is Place.FOLDER:
            return self._path(shelf.folder_id)
        return addon.get_string(strings.SEARCH_RESULTS).format(shelf.text) if shelf.place is Place.SEARCH else addon.get_string(_NAMES[shelf.place])

    def _message(self) -> str:
        """Return the number of favourites shown, or why there are none."""
        shelf = self.shelf
        if self.entries:
            return "" if shelf.place is Place.TRASH else addon.get_string(strings.FAVOURITES_COUNT).format(len(self.entries))
        is_above = shelf.place is Place.FOLDER and shelf.folder_id != ROOT_ID and shelf.has_subfolders(shelf.folder_id)
        return addon.get_string(strings.IN_SUBFOLDERS if is_above else _EMPTY[shelf.place])


def _entry_item(entry: ListEntry, folder: str = "") -> xbmcgui.ListItem:
    """Return a favourite as Kodi shows it.

    Args:
        entry: The entry of the classic pages.
        folder: Path of its folder, when it is not the one shown.
    """
    item = xbmcgui.ListItem(entry.label, offscreen=True)
    item.setArt({"thumb": entry.icon, "poster": entry.poster})
    kind = addon.get_string(_KINDS[entry.media]) if entry.media in _KINDS else ""
    item.setProperty(DETAILS_PROPERTY, DETAILS_SEPARATOR.join(text for text in (kind, str(entry.year or "")) if text))
    item.setProperty(FOLDER_PROPERTY, folder)
    item.setProperty(PLOT_PROPERTY, entry.description)
    return item
