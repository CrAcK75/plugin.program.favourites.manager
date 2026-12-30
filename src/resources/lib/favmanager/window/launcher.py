"""Opening of the full screen interface, and of the classic pages when the user turns it off."""

from __future__ import annotations

from resources.lib.favmanager.features import backup, trash
from resources.lib.favmanager.kodi import windows
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import url_for
from resources.lib.favmanager.window.library_window import WINDOW_FILE, Commands, LibraryWindow
from resources.lib.favmanager.window.shelf import Shelf


def open_window(commands: Commands) -> None:
    """Show the interface until the user leaves it, or go back to the one already open.

    The home of Kodi is activated first. Kodi keeps each window once in its history: a favourite opened from an interface
    over the same window would take its place, and back would read the main page, which opens another interface.

    Args:
        commands: How to run what the user asks.

    Raises:
        AddonError: If the library cannot be read.
    """
    if windows.show_open_interface():
        return
    backup.start_daily_backup()
    trash.purge_expired()
    store = library_store()
    fingerprint = store.fingerprint()
    shelf = Shelf(store.load())
    page_window = windows.page_window()
    windows.activate(windows.HOME_WINDOW_ID)
    if LibraryWindow(*windows.skin_file(WINDOW_FILE)).show_library(shelf, fingerprint, commands):
        windows.open_page(page_window, url_for("/"))
