"""Choice of the items to show. A hidden item disappears from the pages and from the widgets but is not deleted."""

from __future__ import annotations

from resources.lib.favmanager.features import manage
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request


def hide(request: Request, item_id: str) -> None:
    """Hide an item."""
    with library_store().edit() as library:
        library.update(item_id, hidden=True)
    manage.refresh()


def choose_shown(request: Request, item_id: str) -> None:
    """Show the content of a folder with a tick on the visible items, and save the new ticks."""
    items = library_store().load().children(item_id)
    if not items:
        dialogs.notify(addon.get_string(strings.FOLDER_IS_EMPTY))
        return
    shown = [index for index, item in enumerate(items) if not item.hidden]
    chosen = dialogs.choose_many(addon.get_string(strings.CHOOSE_SHOWN), [item.name for item in items], shown)
    if chosen is None or chosen == shown:
        return
    changed = {items[index].id: index not in chosen for index in set(chosen) ^ set(shown)}
    with library_store().edit() as library:
        # The library can change while the user chooses: only the items still in the folder are updated.
        for item in library.children(item_id):
            if item.id in changed:
                library.update(item.id, hidden=changed[item.id])
    manage.refresh()
