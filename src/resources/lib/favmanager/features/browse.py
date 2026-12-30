"""The pages of the folders."""

from __future__ import annotations

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, icons, listing, strings
from resources.lib.favmanager.kodi.images import is_poster
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.listing import ListEntry, menu_command
from resources.lib.favmanager.kodi.router import Request, url_for
from resources.lib.favmanager.model.item import ROOT_ID, ContentMode, Item, MediaKind, SortMode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.page_content import page_content, shown_media
from resources.lib.favmanager.storage.image_store import ImageStore


def show_root(request: Request) -> None:
    """Show the root folder."""
    show_folder(request, ROOT_ID)


def show_folder(request: Request, item_id: str) -> None:
    """Show the content of a folder.

    Args:
        request: The request.
        item_id: Id of the folder.

    Raises:
        AddonError: ``ITEM_NOT_FOUND`` if the id is unknown or is a favourite.
    """
    library = library_store().load()
    folder = library.get(item_id)
    if not folder.is_folder:
        raise AddonError(ErrorCode.ITEM_NOT_FOUND, item_id)
    images = image_store()
    shown = library.shown_children(item_id)
    content = page_content(folder, shown)
    entries = [_item_entry(item, folder, content, images) for item in shown]
    if addon.show_commands() and not listing.is_widget():
        entries.extend(commands(library, folder))
    title = addon.ADDON_NAME if item_id == ROOT_ID else folder.name
    listing.show(request.handle, title, entries, content)


def _item_entry(item: Item, folder: Item, content: ContentMode, images: ImageStore) -> ListEntry:
    """Return the entry of an item.

    Args:
        item: The item.
        folder: The folder that contains it.
        content: The content of the page.
        images: The store of the images.
    """
    image = images.resolve(item.icon)
    media = shown_media(item, content)
    is_title = media is not MediaKind.OTHER or (content is ContentMode.MIXED and not item.is_folder)
    return ListEntry(
        label=item_label(item),
        url=url_for(f"/{'folder' if item.is_folder else 'open'}/{item.id}"),
        is_folder=item.is_folder,
        icon=image or (icons.FOLDER if item.is_folder else icons.FAVOURITE),
        fanart=images.resolve(item.fanart),
        poster=image if is_title and is_poster(image) else "",
        description=item.description,
        media=media,
        year=item.year,
        menu=item_menu(item, folder),
    )


def item_label(item: Item) -> str:
    """Return the name of an item, in its colour."""
    return f"[COLOR {item.colour}]{item.name}[/COLOR]" if item.colour else item.name


def item_menu(item: Item, folder: Item) -> list[tuple[str, str]]:
    """Return the context menu of an item.

    Args:
        item: The item.
        folder: The folder that contains it.

    Returns:
        The pairs (label, command).
    """
    actions = [(strings.RENAME, "rename"), (strings.MOVE_TO, "move"), (strings.COPY_TO, "copy")]
    if folder.sort is SortMode.MANUAL:
        actions += [(strings.MOVE_UP, "up"), (strings.MOVE_DOWN, "down"), (strings.CHANGE_POSITION, "position")]
    actions.append((strings.CHANGE_APPEARANCE, "appearance"))
    if item.is_folder:
        actions += [(strings.CHANGE_SORT, "sort"), (strings.CHANGE_CONTENT, "content"), (strings.CHOOSE_SHOWN, "choose")]
    actions += [(strings.HIDE, "hide"), (strings.DELETE, "delete")]
    menu = [_menu_entry(label, f"/{route}/{item.id}") for label, route in actions]
    return [*menu, _menu_entry(strings.DELETE_MANY, f"/delete-many/{folder.id}")]


def commands(library: Library, folder: Item) -> list[ListEntry]:
    """Return the command entries shown after the content of a folder.

    Args:
        library: The library.
        folder: The folder.
    """
    result = [
        ListEntry(
            label=addon.get_string(strings.NEW_FOLDER),
            url=url_for(f"/new/{folder.id}"),
            is_folder=False,
            icon=icons.NEW_FOLDER,
            menu=[_menu_entry(strings.CHANGE_SORT, f"/sort/{folder.id}"), _menu_entry(strings.CHANGE_CONTENT, f"/content/{folder.id}")],
        )
    ]
    if library.children(folder.id):
        result.append(ListEntry(addon.get_string(strings.CHOOSE_SHOWN), url_for(f"/choose/{folder.id}"), False, icons.CHOOSE))
    if folder.id == ROOT_ID:
        result.append(ListEntry(addon.get_string(strings.KODI_FAVOURITES), url_for("/kodi"), True, icons.KODI_FAVOURITES))
        if addon.sync_enabled():
            result.append(ListEntry(addon.get_string(strings.SYNC_NOW), url_for("/sync"), False, icons.SYNC))
        if library.trash():
            result.append(ListEntry(addon.get_string(strings.TRASH), url_for("/trash"), True, icons.TRASH))
        result.append(ListEntry(addon.get_string(strings.SETTINGS), url_for("/settings"), False, icons.SETTINGS))
    return result


def show_settings(request: Request) -> None:
    """Open the settings of the addon."""
    addon.open_settings()


def _menu_entry(label: int, path: str) -> tuple[str, str]:
    """Return a context menu entry that runs a route."""
    return addon.get_string(label), menu_command(url_for(path))
