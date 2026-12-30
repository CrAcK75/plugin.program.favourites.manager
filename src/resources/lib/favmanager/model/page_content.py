"""What the page of a folder contains: films, series, both or anything else."""

from __future__ import annotations

from collections.abc import Iterable

from resources.lib.favmanager.model.item import ContentMode, Item, MediaKind

_MODES = {MediaKind.MOVIE: ContentMode.MOVIES, MediaKind.SERIES: ContentMode.SERIES}
_KINDS = {mode: kind for kind, mode in _MODES.items()}


def page_content(folder: Item, shown: Iterable[Item]) -> ContentMode:
    """Return the content of the page of a folder.

    The choice of the user wins. Otherwise the page has a content only when everything in it is a film or a series: a
    subfolder is something else.

    Args:
        folder: The folder.
        shown: The items of the page.

    Returns:
        The content, ``AUTO`` when the page is a plain list.
    """
    if folder.content is not ContentMode.AUTO:
        return folder.content
    kinds = {item.media for item in shown}
    if not kinds or MediaKind.OTHER in kinds:
        return ContentMode.AUTO
    return _MODES[kinds.pop()] if len(kinds) == 1 else ContentMode.MIXED


def shown_media(item: Item, content: ContentMode) -> MediaKind:
    """Return what an item is in a page.

    In a folder that the user declared of films, or of series, the favourites saved without their kind are of that kind.

    Args:
        item: The item.
        content: The content of the page.
    """
    if item.is_folder or item.media is not MediaKind.OTHER:
        return item.media
    return _KINDS.get(content, MediaKind.OTHER)
