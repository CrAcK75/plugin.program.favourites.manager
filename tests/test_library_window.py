"""Tests of the full screen interface, with stand-ins for its lists and for the keys of the user."""

from __future__ import annotations

import types
from typing import Any, Callable

import pytest
import xbmcgui

from conftest import FakeKodi, FakeListItem
from resources.lib.favmanager import main
from resources.lib.favmanager.kodi import addon, windows
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.model.item import ROOT_ID, MediaKind
from resources.lib.favmanager.window import library_window
from resources.lib.favmanager.window.library_window import ENTRIES_PANEL, ROWS_LIST, SEARCH_BUTTON, SETTINGS_BUTTON, LibraryWindow
from resources.lib.favmanager.window.shelf import Shelf

# Added to the folders in the column.
FIXED_ROWS = ["New folder...", "Kodi favourites", "Trash"]


class FakeList:
    """Stand-in for a list control, with its rows and the selected position."""

    def __init__(self) -> None:
        self.items: list[FakeListItem] = []
        self.position = 0

    def reset(self) -> None:
        self.items = []
        self.position = 0

    def addItems(self, items: list[Any]) -> None:  # noqa: N802 - Kodi API
        self.items.extend(items)

    def selectItem(self, item: int) -> None:  # noqa: N802 - Kodi API
        self.position = item


class FakeLibraryWindow(LibraryWindow):
    """The interface over fake lists. ``doModal`` runs what the user of the test does."""

    user: Callable[[FakeLibraryWindow], None]

    def __new__(cls, *_: object) -> FakeLibraryWindow:
        """Skip the arguments of Kodi."""
        return object.__new__(cls)

    def __init__(self, *_: object) -> None:
        self.lists = {ROWS_LIST: FakeList(), ENTRIES_PANEL: FakeList()}
        self.properties: dict[str, str] = {}
        self.focus_id = 0
        self.is_closed = False
        self.under_dialog = False

    def doModal(self) -> None:  # noqa: N802 - Kodi API
        self.onInit()
        self.user(self)

    def close(self) -> None:
        self.is_closed = True

    def getControl(self, controlId: int) -> Any:  # noqa: N802, N803 - Kodi API
        return self.lists[controlId]

    def getFocusId(self) -> int:  # noqa: N802 - Kodi API
        return self.focus_id

    def setFocusId(self, controlId: int) -> None:  # noqa: N802, N803 - Kodi API
        assert controlId not in self.lists or self.lists[controlId].items, "Kodi does not select an empty list"
        self.focus_id = controlId

    def setProperty(self, key: str, value: str) -> None:  # noqa: N802 - Kodi API
        self.properties[key] = value

    def row_property(self, list_id: int, name: str) -> str:
        """Return what Kodi tells of the selected row."""
        control = self.lists[list_id]
        return "" if self.under_dialog or not control.items else control.items[control.position].getProperty(name)

    def labels(self, list_id: int = ENTRIES_PANEL) -> list[str]:
        """Return the names in a list, without the indentation."""
        return [item.getLabel().strip() for item in self.lists[list_id].items]

    def selected_label(self) -> str:
        """Return the name selected in the list that has the selection."""
        return self.labels(self.focus_id)[self.lists[self.focus_id].position]

    def press(self, action_id: int) -> None:
        """Press a key."""
        self.onAction(types.SimpleNamespace(getId=lambda: action_id))  # type: ignore[arg-type]

    def move_to(self, list_id: int, label: str) -> None:
        """Select a row with the arrows."""
        self.focus_id = list_id
        self.lists[list_id].position = self.labels(list_id).index(label)
        self.press(xbmcgui.ACTION_MOVE_DOWN)

    def click(self, control_id: int, label: str = "") -> None:
        """Press OK on a control or on a row, which Kodi tells twice."""
        if label:
            self.move_to(control_id, label)
        self.focus_id = control_id
        self.onClick(control_id)
        self.press(xbmcgui.ACTION_SELECT_ITEM)

    def menu(self, list_id: int, label: str) -> None:
        """Press the menu key on a row."""
        self.move_to(list_id, label)
        self.press(xbmcgui.ACTION_CONTEXT_MENU)


Show = Callable[[Callable[[FakeLibraryWindow], None]], bool]


@pytest.fixture
def ids(kodi: FakeKodi) -> dict[str, str]:
    """Fill the library: Films with a subfolder and two favourites, an empty Music. Return the ids by name."""
    with library_store().edit() as library:
        films = library.add_folder(ROOT_ID, "Films")
        old = library.add_folder(films.id, "Old")
        items = [
            films,
            old,
            library.add_folder(ROOT_ID, "Music"),
            library.add_favourite(films.id, "The Reef", "PlayMedia(reef)"),
            library.add_favourite(films.id, "Harbour", "PlayMedia(harbour)"),
            library.add_favourite(old.id, "Silent", "PlayMedia(silent)"),
        ]
        library.update(items[3].id, media=MediaKind.MOVIE, year=1999, description="A plot")
        return {item.name: item.id for item in items}


class Clock:
    """A clock that goes on at every reading."""

    step = 1.0
    now = 0.0

    def monotonic(self) -> float:
        """Return the seconds."""
        self.now += self.step
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Replace the clock of the interface."""
    result = Clock()
    monkeypatch.setattr(library_window, "time", result)
    return result


@pytest.fixture
def show(kodi: FakeKodi, ids: dict[str, str], clock: Clock, monkeypatch: pytest.MonkeyPatch) -> Show:
    """Return how to show the interface to a user, with the library filled."""
    kodi.window_enabled = True
    monkeypatch.setattr(windows, "note_interface", lambda window: None)
    monkeypatch.setattr(windows, "forget_interface", lambda: None)
    monkeypatch.setattr(windows, "is_interface_shown", lambda: True)

    def show(user: Callable[[FakeLibraryWindow], None]) -> bool:
        window = FakeLibraryWindow()
        window.user = user
        monkeypatch.setattr(windows, "row_property", window.row_property)
        store = library_store()
        return window.show_library(Shelf(store.load()), store.fingerprint(), library_window.Commands(main.run_url, main.guarded))

    return show


def test_opening_shows_the_first_folder_with_favourites(show: Show) -> None:
    """Its row is selected, and the card has kind, year and plot."""

    def user(window: FakeLibraryWindow) -> None:
        assert window.labels(ROWS_LIST) == ["Without a folder", "Films", "Music", *FIXED_ROWS]
        assert (window.focus_id, window.selected_label()) == (ROWS_LIST, "Films")
        assert window.labels() == ["The Reef", "Harbour"]
        assert window.properties["heading"] == "Favourites Manager / Films"
        assert window.properties["message"] == "Favourites: 2"
        reef = window.lists[ENTRIES_PANEL].items[0]
        assert [reef.getProperty(name) for name in ("details", "plot", "folder")] == ["Film - 1999", "A plot", ""]
        assert window.lists[ROWS_LIST].items[1].getProperty("count") == "3"

    assert not show(user)


def test_moving_in_the_column_shows_each_row(show: Show) -> None:
    """An empty folder says it."""

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ROWS_LIST, "Music")
        assert (window.labels(), window.properties["message"]) == ([], addon.get_string(library_window.strings.FOLDER_IS_EMPTY))
        window.move_to(ROWS_LIST, "Trash")
        assert (window.properties["heading"], window.properties["message"]) == ("Trash", "The trash is empty")

    show(user)


def test_ok_opens_a_folder_with_subfolders_and_enters_the_others(show: Show) -> None:
    """The right arrow always goes to the favourites."""

    def user(window: FakeLibraryWindow) -> None:
        window.click(ROWS_LIST, "Films")
        assert window.labels(ROWS_LIST)[1:4] == ["Films", "Old", "Music"]
        assert (window.focus_id, window.selected_label()) == (ROWS_LIST, "Films")
        window.click(ROWS_LIST, "Old")
        assert (window.focus_id, window.selected_label()) == (ENTRIES_PANEL, "Silent")

    show(user)


def test_favourite_opened_with_ok_pressed_twice_opens_once(kodi: FakeKodi, show: Show) -> None:
    """Two openings together can make Kodi exit; back from the first, another one can be opened."""

    def user(window: FakeLibraryWindow) -> None:
        window.click(ENTRIES_PANEL, "Harbour")
        window.click(ENTRIES_PANEL)
        assert kodi.builtins == ["PlayMedia(harbour)"]
        window.onInit()
        assert (window.focus_id, window.selected_label()) == (ENTRIES_PANEL, "Harbour")
        window.click(ENTRIES_PANEL)
        assert len(kodi.builtins) == 2

    show(user)


def test_rename_and_move_keep_the_selection(kodi: FakeKodi, show: Show) -> None:
    """The commands are those of the classic pages."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices, kodi.texts = ["Rename..."], ["Port"]
        window.menu(ENTRIES_PANEL, "Harbour")
        assert (window.labels(), window.selected_label()) == (["The Reef", "Port"], "Port")
        kodi.choices = ["Move up"]
        window.menu(ENTRIES_PANEL, "Port")
        assert (window.labels(), window.selected_label()) == (["Port", "The Reef"], "Port")

    show(user)
    assert kodi.builtins == []


def test_deleted_favourite_is_restored_from_the_trash(kodi: FakeKodi, show: Show) -> None:
    """After the last item of the trash the selection goes to the column."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices, kodi.confirms = ["Delete"], [True]
        window.menu(ENTRIES_PANEL, "The Reef")
        assert (window.labels(), window.selected_label()) == (["Harbour"], "Harbour")
        window.move_to(ROWS_LIST, "Trash")
        kodi.choices = [0]
        window.click(ENTRIES_PANEL, "The Reef")
        assert (window.focus_id, window.selected_label(), window.properties["message"]) == (ROWS_LIST, "Trash", "The trash is empty")
        window.move_to(ROWS_LIST, "Films")
        assert sorted(window.labels()) == ["Harbour", "The Reef"]

    show(user)


def test_new_folder_is_created_in_the_one_shown_and_selected(kodi: FakeKodi, show: Show) -> None:
    """A cancelled one leaves the selection on the command."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.texts = ["", "Recent"]
        window.click(ROWS_LIST, "New folder...")
        assert window.selected_label() == "New folder..."
        window.click(ROWS_LIST)
        assert (window.selected_label(), window.properties["heading"]) == ("Recent", "Favourites Manager / Films / Recent")

    show(user)


def test_very_deep_folders_keep_room_for_their_name(show: Show, ids: dict[str, str]) -> None:
    """They stop moving to the right."""
    parent = ids["Old"]
    with library_store().edit() as library:
        for level in range(2, 7):
            parent = library.add_folder(parent, f"Level {level}").id

    def user(window: FakeLibraryWindow) -> None:
        for name in ("Films", "Old", "Level 2", "Level 3", "Level 4", "Level 5"):
            window.click(ROWS_LIST, name)
        names = [item.getLabel() for item in window.lists[ROWS_LIST].items]
        indentations = [len(name) - len(name.lstrip()) for name in names if "Level" in name]
        assert indentations == [12, 18, 24, 24, 24]

    show(user)


def test_deleted_folder_leaves_the_one_above(kodi: FakeKodi, show: Show) -> None:
    """The selection stays in the column."""

    def user(window: FakeLibraryWindow) -> None:
        window.click(ROWS_LIST, "Films")
        kodi.choices, kodi.confirms = ["Delete"], [True]
        window.menu(ROWS_LIST, "Old")
        assert (window.focus_id, window.selected_label()) == (ROWS_LIST, "Films")

    show(user)


@pytest.mark.parametrize(("row", "expected"), [("Without a folder", 3), ("New folder...", 0), ("Kodi favourites", 0), ("Trash", 0)])
def test_menu_of_the_other_rows(kodi: FakeKodi, show: Show, row: str, expected: int) -> None:
    """The main folder has the commands on its content; an empty trash and the commands have none."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices = [-1]
        window.menu(ROWS_LIST, row)
        assert [len(labels) for labels in kodi.shown_choices] == ([expected] if expected else [])

    show(user)


def test_hidden_section_comes_back(kodi: FakeKodi, show: Show) -> None:
    """The row of the main folder has the command that the classic page has below the entries."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices = ["Hide", "Choose what to show..."]
        window.menu(ROWS_LIST, "Music")
        assert "Music" not in window.labels(ROWS_LIST)
        kodi.multiple_choices = [[0, 1]]
        window.menu(ROWS_LIST, "Without a folder")
        assert "Music" in window.labels(ROWS_LIST)

    show(user)


def test_menu_of_the_trash_empties_it(kodi: FakeKodi, show: Show, ids: dict[str, str]) -> None:
    """Only when there is something in it."""
    with library_store().edit() as library:
        library.delete(ids["Harbour"])

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices, kodi.confirms = ["Empty the trash"], [True]
        window.menu(ROWS_LIST, "Trash")
        assert (window.labels(), window.selected_label()) == ([], "Trash")

    show(user)


def test_search_shows_the_favourites_found_and_back_ends_it(kodi: FakeKodi, show: Show) -> None:
    """The card tells the folder; the second back closes the interface."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.texts = ["silent"]
        window.click(SEARCH_BUTTON)
        assert (window.focus_id, window.selected_label()) == (ENTRIES_PANEL, "Silent")
        assert window.lists[ENTRIES_PANEL].items[0].getProperty("folder") == "Favourites Manager / Films / Old"
        assert "silent" in window.properties["heading"]
        window.press(xbmcgui.ACTION_NAV_BACK)
        assert (window.focus_id, window.selected_label(), window.labels()) == (ROWS_LIST, "Films", ["The Reef", "Harbour"])
        assert not window.is_closed
        window.press(xbmcgui.ACTION_NAV_BACK)
        assert window.is_closed

    assert not show(user)


def test_search_without_results_or_cancelled(kodi: FakeKodi, show: Show) -> None:
    """The selection stays on the button."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.texts = ["", "zzz"]
        window.click(SEARCH_BUTTON)
        assert window.labels() == ["The Reef", "Harbour"]
        window.click(SEARCH_BUTTON)
        assert (window.labels(), window.focus_id) == ([], SEARCH_BUTTON)

    show(user)


def test_change_from_outside_is_read_at_the_next_key(show: Show, ids: dict[str, str]) -> None:
    """The synchronization works while the interface is open."""

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ENTRIES_PANEL, "Harbour")
        with library_store().edit() as library:
            library.delete(ids["The Reef"])
        window.press(xbmcgui.ACTION_MOVE_LEFT)
        assert (window.labels(), window.selected_label()) == (["Harbour"], "Harbour")

    show(user)


def test_unreadable_change_is_told_once_and_keeps_what_is_shown(kodi: FakeKodi, show: Show) -> None:
    """The user can still go back."""

    def user(window: FakeLibraryWindow) -> None:
        for name in ("library.json", "library.bak.json"):
            (addon.profile_dir() / name).write_bytes(b"broken")
        window.press(xbmcgui.ACTION_MOVE_DOWN)
        window.press(xbmcgui.ACTION_MOVE_DOWN)
        assert len(kodi.notifications) == 1
        assert window.labels() == ["The Reef", "Harbour"]

    show(user)


def test_skin_loaded_again_keeps_the_selection(show: Show) -> None:
    """Kodi has destroyed the lists: nothing can be asked to them."""

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ENTRIES_PANEL, "Harbour")
        for control in window.lists.values():
            control.reset()
        window.onInit()
        assert (window.focus_id, window.selected_label()) == (ENTRIES_PANEL, "Harbour")

    show(user)


def test_position_known_is_used_while_kodi_does_not_tell_it(kodi: FakeKodi, show: Show) -> None:
    """Under a dialog, and just after a filling, Kodi tells nothing or the rows of before."""

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ENTRIES_PANEL, "Harbour")
        window.under_dialog = True
        kodi.choices = [-1]
        window.press(xbmcgui.ACTION_CONTEXT_MENU)
        window.click(ENTRIES_PANEL)
        assert kodi.builtins == ["PlayMedia(harbour)"]

    show(user)


def test_late_click_does_not_open_the_settings_again(show: Show, clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi gives it when the user has closed them."""
    opened: list[bool] = []
    monkeypatch.setattr(addon, "open_settings", lambda: opened.append(True))

    def user(window: FakeLibraryWindow) -> None:
        window.click(SETTINGS_BUTTON)
        clock.step = 0.01
        window.click(SETTINGS_BUTTON)
        assert opened == [True]

    show(user)


def test_late_click_on_a_folder_does_not_open_its_first_favourite(kodi: FakeKodi, show: Show, clock: Clock) -> None:
    """The first of the two has moved the selection there."""

    def user(window: FakeLibraryWindow) -> None:
        window.click(ROWS_LIST, "Films")
        clock.step = 0.01
        window.click(ROWS_LIST, "Old")
        window.click(ENTRIES_PANEL)
        assert (window.focus_id, kodi.builtins) == (ENTRIES_PANEL, [])

    show(user)


def test_back_from_a_search_shows_the_trash_again(kodi: FakeKodi, show: Show, ids: dict[str, str]) -> None:
    """The column and what is beside it always agree."""
    with library_store().edit() as library:
        library.delete(ids["Harbour"])

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ROWS_LIST, "Trash")
        kodi.texts = ["reef", "silent"]
        window.click(SEARCH_BUTTON)
        window.click(SEARCH_BUTTON)
        window.press(xbmcgui.ACTION_NAV_BACK)
        assert (window.selected_label(), window.properties["heading"], window.labels()) == ("Trash", "Trash", ["Harbour"])

    show(user)


def test_order_changes_among_what_is_seen_together(kodi: FakeKodi, show: Show) -> None:
    """The folder Old is before the favourites in the page, but not in the interface; the results have another order."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.choices = ["Move up", "Move up"]
        window.menu(ENTRIES_PANEL, "The Reef")
        window.menu(ENTRIES_PANEL, "Harbour")
        assert window.labels() == ["Harbour", "The Reef"]
        kodi.choices = [-1]
        window.menu(ENTRIES_PANEL, "The Reef")
        kodi.choices, kodi.texts = ["Change position...", -1], ["reef"]
        window.menu(ENTRIES_PANEL, "The Reef")
        assert kodi.shown_choices[-1] == ["Harbour", "At the end"]
        window.click(SEARCH_BUTTON)
        kodi.choices = [-1]
        window.menu(ENTRIES_PANEL, "The Reef")
        assert "Move up" not in kodi.shown_choices[-1]

    show(user)
    assert [item.name for item in library_store().load().shown_children(ROOT_ID)] == ["Films", "Music"]


def test_mouse_going_over_the_column_changes_nothing(show: Show) -> None:
    """The row of what is shown is selected again when the mouse leaves the column."""

    def user(window: FakeLibraryWindow) -> None:
        window.focus_id = ROWS_LIST
        window.lists[ROWS_LIST].position = 2
        window.press(xbmcgui.ACTION_MOUSE_MOVE)
        assert window.labels() == ["The Reef", "Harbour"]
        window.focus_id = ENTRIES_PANEL
        window.press(xbmcgui.ACTION_MOUSE_MOVE)
        assert window.labels(ROWS_LIST)[window.lists[ROWS_LIST].position] == "Films"
        assert window.focus_id == ENTRIES_PANEL

    show(user)


def test_unreadable_kodi_favourites_are_not_told_as_missing(kodi: FakeKodi, show: Show) -> None:
    """The notification tells what happened."""
    (kodi.profile / "favourites.xml").write_text("<broken", encoding="utf-8")

    def user(window: FakeLibraryWindow) -> None:
        window.move_to(ROWS_LIST, "Kodi favourites")
        assert (window.properties["message"], len(kodi.notifications)) == ("", 1)

    show(user)


def test_late_click_after_a_command_is_ignored(kodi: FakeKodi, show: Show, clock: Clock) -> None:
    """The second OK of two, given while Kodi was opening the dialog of the first."""

    def user(window: FakeLibraryWindow) -> None:
        kodi.texts = ["", "never asked"]
        window.click(SEARCH_BUTTON)
        clock.step = 0.01
        window.click(SEARCH_BUTTON)
        assert kodi.texts == ["never asked"]

    show(user)


def test_actions_over_another_window_are_ignored(kodi: FakeKodi, show: Show, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi goes on telling them to the interface while a page opened from it is shown."""

    def user(window: FakeLibraryWindow) -> None:
        monkeypatch.setattr(windows, "is_interface_shown", lambda: False)
        window.press(xbmcgui.ACTION_NAV_BACK)
        window.click(ENTRIES_PANEL)
        assert not window.is_closed
        assert kodi.builtins == []

    show(user)


@pytest.mark.parametrize("is_turned_off", [False, True])
def test_interface_closes_when_it_is_turned_off(kodi: FakeKodi, show: Show, monkeypatch: pytest.MonkeyPatch, is_turned_off: bool) -> None:
    """The other settings leave it open."""

    def user(window: FakeLibraryWindow) -> None:
        def change() -> None:
            kodi.window_enabled = not is_turned_off
            window.follow_settings()

        monkeypatch.setattr(addon, "open_settings", change)
        window.click(SETTINGS_BUTTON)
        assert window.is_closed == is_turned_off

    assert show(user) == is_turned_off
