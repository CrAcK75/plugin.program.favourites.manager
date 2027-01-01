"""Update of the addresses of the images when an addon tells where it keeps those of its favourites now."""

from __future__ import annotations

from resources.lib.favmanager.features import sync
from resources.lib.favmanager.formats.image_folder import ImageFolder, parse_image_folder
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.library import Library


def update_image_folder(request: Request) -> None:
    """Give to the favourites of an addon the current addresses of their images. Other addons run this command.

    It asks and shows nothing. The library is synchronized before the change: a change wins over a deletion, so an old
    library would bring back the favourites deleted on another device. The automatic synchronization sends the result.

    Args:
        request: The request, with the parameters read by ``parse_image_folder``.

    Raises:
        AddonError: If the library cannot be read or written.
    """
    folder = parse_image_folder(request.query)
    if folder is None:
        addon.log("The declared folder of the images is not valid")
        return
    if not _changes(library_store().load(), folder) or not sync.bring_up_to_date():
        return
    with library_store().edit() as library:
        changes = _changes(library, folder)
        for item_id, images in changes.items():
            library.update(item_id, **images)
    addon.log("Favourites with a new address of their images: %s", len(changes))


def _changes(library: Library, folder: ImageFolder) -> dict[str, dict[str, str]]:
    """Return the new images of the favourites out of the trash whose address is no longer the current one, by id."""
    changes: dict[str, dict[str, str]] = {}
    for item in library.items():
        if item.is_folder or library.is_trashed(item.id) or not folder.concerns(item.command):
            continue
        images = {"icon": folder.current_image(item.icon), "fanart": folder.current_image(item.fanart)}
        if images != {"icon": item.icon, "fanart": item.fanart}:
            changes[item.id] = images
    return changes
