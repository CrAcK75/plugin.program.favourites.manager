"""The pages of the folders."""

from __future__ import annotations

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, icons, listing, strings, windows
from resources.lib.favmanager.kodi.images import is_poster
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.listing import ListEntry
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
    shown = library.shown_children(item_id)
    content = page_content(folder, shown)
    images = image_store()
    entries = [item_entry(item, folder, content, images) for item in shown]
    if addon.show_commands() and not listing.is_widget():
        entries.extend(commands(library, folder))
    title = addon.ADDON_NAME if item_id == ROOT_ID else folder.name
    listing.show(request.handle, title, entries, content)


def item_entry(item: Item, folder: Item, content: ContentMode, images: ImageStore, in_order: bool = True) -> ListEntry:
    """Return the entry of an item.

    Args:
        item: The item.
        folder: The folder that contains it.
        content: The content of the page.
        images: The store of the images.
        in_order: False when the items are not shown in the order of the folder.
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
        menu=item_menu(item, folder, in_order),
    )


def item_label(item: Item) -> str:
    """Return the name of an item, in its colour."""
    return f"[COLOR {item.colour}]{item.name}[/COLOR]" if item.colour else item.name


def item_menu(item: Item, folder: Item, in_order: bool = True) -> list[tuple[str, str]]:
    """Return the context menu of an item.

    Args:
        item: The item.
        folder: The folder that contains it.
        in_order: False to leave out the commands that change the order, where it is not seen.

    Returns:
        The pairs (label, URL).
    """
    actions = [(strings.RENAME, "rename"), (strings.MOVE_TO, "move"), (strings.COPY_TO, "copy")]
    if in_order and folder.sort is SortMode.MANUAL:
        actions += [(strings.MOVE_UP, "up"), (strings.MOVE_DOWN, "down"), (strings.CHANGE_POSITION, "position")]
    actions.append((strings.CHANGE_APPEARANCE, "appearance"))
    if item.is_folder:
        actions += [(strings.CHANGE_SORT, "sort"), (strings.CHANGE_CONTENT, "content"), (strings.CHOOSE_SHOWN, "choose")]
    actions += [(strings.HIDE, "hide"), (strings.DELETE, "delete")]
    menu = [_menu_entry(label, f"/{route}/{item.id}") for label, route in actions]
    return [*menu, _menu_entry(strings.DELETE_MANY, f"/delete-many/{folder.id}")]


def folder_menu(folder: Item) -> list[tuple[str, str]]:
    """Return the context menu entries on the content of a folder, the only ones that the main folder has."""
    return [_menu_entry(strings.CHANGE_SORT, f"/sort/{folder.id}"), _menu_entry(strings.CHANGE_CONTENT, f"/content/{folder.id}")]


def main_folder_menu(library: Library) -> list[tuple[str, str]]:
    """Return the context menu of the main folder where it is written as a row, which has not the commands of its page."""
    menu = folder_menu(library.get(ROOT_ID))
    return [*menu, _menu_entry(strings.CHOOSE_SHOWN, f"/choose/{ROOT_ID}")] if library.children(ROOT_ID) else menu


def commands(library: Library, folder: Item) -> list[ListEntry]:
    """Return the command entries shown after the content of a folder.

    Args:
        library: The library.
        folder: The folder.
    """
    label, url = _menu_entry(strings.NEW_FOLDER, f"/new/{folder.id}")
    result = [ListEntry(label, url, False, icons.NEW_FOLDER, menu=folder_menu(folder))]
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
    """Open the settings; when the full screen interface is turned on from the main page, it opens at once.

    The page is read again: it opens the interface, as when the user enters the addon.
    """
    if addon.open_settings() and windows.is_shown(url_for("/")):
        windows.refresh_page()


def _menu_entry(label: int, path: str) -> tuple[str, str]:
    """Return a context menu entry that runs a route."""
    return addon.get_string(label), url_for(path)
