"""The page of the Kodi favourites, with copy and move into the library."""

from __future__ import annotations

from resources.lib.favmanager.features import manage
from resources.lib.favmanager.features.add_item import Candidate, add_candidate
from resources.lib.favmanager.features.browse import FAVOURITE_ICON
from resources.lib.favmanager.features.open_item import open_command
from resources.lib.favmanager.kodi import addon, dialogs, listing, strings
from resources.lib.favmanager.kodi.kodi_favourites import find_favourite, read_favourites, remove_favourite
from resources.lib.favmanager.kodi.listing import ListEntry, menu_command
from resources.lib.favmanager.kodi.router import Request, url_for


def show_kodi_favourites(request: Request) -> None:
    """List the favourites of Kodi."""
    entries = [
        ListEntry(
            label=favourite.name,
            url=url_for("/kodi/open", command=favourite.command),
            is_folder=False,
            icon=favourite.icon or FAVOURITE_ICON,
            menu=[
                (addon.get_string(label), menu_command(url_for(path, command=favourite.command)))
                for label, path in ((strings.COPY_TO_ADDON, "/kodi/copy"), (strings.MOVE_TO_ADDON, "/kodi/move"))
            ],
        )
        for favourite in read_favourites()
    ]
    listing.show(request.handle, addon.get_string(strings.KODI_FAVOURITES), entries)


def open_kodi_favourite(request: Request) -> None:
    """Run the command of a Kodi favourite."""
    open_command(request, request.query.get("command", ""))


def copy_kodi_favourite(request: Request) -> None:
    """Copy a Kodi favourite into the library."""
    _add(request.query.get("command", ""))


def move_kodi_favourite(request: Request) -> None:
    """Copy a Kodi favourite into the library, then remove it from Kodi."""
    command = request.query.get("command", "")
    if not _add(command):
        return
    if not remove_favourite(command):
        dialogs.notify(addon.get_string(strings.NOT_REMOVED_FROM_KODI), error=True)
        return
    manage.refresh()


def _add(command: str) -> bool:
    """Add the Kodi favourite with a command to a chosen folder."""
    favourite = find_favourite(command)
    return add_candidate(Candidate(favourite.name, favourite.command, favourite.icon))
