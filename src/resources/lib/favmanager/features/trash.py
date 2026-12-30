"""The trash: the deleted items, which can be restored until they are too old, and the images left without items."""

from __future__ import annotations

import time
from datetime import datetime

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import manage
from resources.lib.favmanager.kodi import addon, dialogs, icons, listing, strings
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.listing import ListEntry
from resources.lib.favmanager.kodi.router import Request, url_for
from resources.lib.favmanager.model.item import ROOT_ID, Item
from resources.lib.favmanager.model.library import Library, deleted_at, now_ms
from resources.lib.favmanager.storage.image_store import image_references

RETENTION_DAYS = 30
_DAY_MS = 24 * 60 * 60 * 1000


def show_trash(request: Request) -> None:
    """List the deleted items, the last ones first, and the commands of the trash."""
    purge_expired()
    entries = trash_entries(library_store().load())
    if entries and not listing.is_widget():
        entries += trash_commands()
    listing.show(request.handle, addon.get_string(strings.TRASH), entries)


def trash_entries(library: Library) -> list[ListEntry]:
    """Return the entries of the deleted items, the last ones first."""
    images = image_store()
    return [
        ListEntry(
            label=item.name,
            url=url_for(f"/trash/open/{item.id}"),
            is_folder=False,
            icon=images.resolve(item.icon) or (icons.FOLDER if item.is_folder else icons.FAVOURITE),
            fanart=images.resolve(item.fanart),
            description=_description(item),
            menu=[
                (addon.get_string(strings.RESTORE_ITEM), url_for(f"/trash/restore/{item.id}")),
                (addon.get_string(strings.DELETE_FOR_GOOD), url_for(f"/trash/purge/{item.id}")),
            ],
        )
        for item in library.trash()
    ]


def trash_commands() -> list[ListEntry]:
    """Return the commands for more than one deleted item."""
    return [
        ListEntry(addon.get_string(strings.RESTORE_MANY), url_for("/trash/restore"), False, icons.CHOOSE),
        ListEntry(addon.get_string(strings.EMPTY_TRASH), url_for("/trash/empty"), False, icons.TRASH),
    ]


def open_trashed(request: Request, item_id: str) -> None:
    """Ask what to do with a deleted item."""
    item = _find(item_id)
    actions = [addon.get_string(strings.RESTORE_ITEM), addon.get_string(strings.DELETE_FOR_GOOD)]
    index = dialogs.choose(item.name, actions)
    if index == 0:
        restore(request, item_id)
    elif index == 1:
        purge(request, item_id)


def restore(request: Request, item_id: str) -> None:
    """Take an item out of the trash and tell where it is."""
    _find(item_id)
    with library_store().edit() as library:
        parent = library.get(library.restore(item_id).parent)
    name = addon.ADDON_NAME if parent.id == ROOT_ID else parent.name
    dialogs.notify(addon.get_string(strings.RESTORED_TO).format(name))
    manage.refresh()


def restore_many(request: Request) -> None:
    """Ask which items to take out of the trash."""
    items = library_store().load().trash()
    chosen = dialogs.choose_many(addon.get_string(strings.RESTORE_MANY), [item.name for item in items])
    if not chosen:
        return
    wanted = {items[index].id for index in chosen}
    with library_store().edit() as library:
        # Two restored items can be one inside the other: the folders go first, so the content stays in them.
        found = [item for item in library.trash() if item.id in wanted]
        for item in sorted(found, key=lambda item: not item.is_folder):
            library.restore(item.id)
    dialogs.notify(addon.get_string(strings.ITEMS_RESTORED).format(len(found)))
    manage.refresh()


def purge(request: Request, item_id: str) -> None:
    """Remove an item of the trash for good, after a confirmation."""
    item = _find(item_id)
    if not dialogs.confirm(addon.get_string(strings.CONFIRM_DELETE_FOR_GOOD).format(item.name)):
        return
    with library_store().edit() as library:
        library.purge([item_id])
    manage.refresh()


def empty(request: Request) -> None:
    """Remove for good everything in the trash, after a confirmation."""
    ids = [item.id for item in library_store().load().trash()]
    if not dialogs.confirm(addon.get_string(strings.CONFIRM_EMPTY_TRASH).format(len(ids))):
        return
    with library_store().edit() as library:
        library.purge(ids)
    manage.refresh()


def purge_expired() -> None:
    """Remove for good what was deleted too long ago. A failure is only logged: the next time will do it."""
    limit = now_ms() - RETENTION_DAYS * _DAY_MS
    try:
        expired = [item.id for item in library_store().load().trash() if 0 < deleted_at(item) < limit]
        if not expired:
            return
        with library_store().edit() as library:
            library.purge(expired)
    except AddonError as error:
        addon.log("The trash was not cleaned: %s", error, level=xbmc.LOGWARNING)
        return
    addon.log("Old items removed from the trash: %s", len(expired))


def delete_unused_images() -> None:
    """Delete the images that no item uses, not even in the trash. A failure is only logged.

    Nothing is deleted when the library cannot be read, or when its file was lost: its content can still come back.
    """
    store = library_store()
    try:
        if not store.is_intact():
            return
        deleted = image_store().clean(image_references(store.load().items()), time.time())
    except (AddonError, OSError) as error:
        addon.log("The unused images were not deleted: %s", error, level=xbmc.LOGWARNING)
        return
    if deleted:
        addon.log("Unused images deleted: %s", deleted)


def _find(item_id: str) -> Item:
    """Return an item listed in the trash, raising ``ITEM_NOT_FOUND`` when it is no longer there."""
    for item in library_store().load().trash():
        if item.id == item_id:
            return item
    raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id)


def _description(item: Item) -> str:
    """Return the text that tells when an item was deleted, empty when it is not known."""
    moment = deleted_at(item)
    if not moment:
        return ""
    day = datetime.fromtimestamp(moment / 1000).strftime("%Y-%m-%d")
    return addon.get_string(strings.DELETED_ON).format(day, RETENTION_DAYS)
