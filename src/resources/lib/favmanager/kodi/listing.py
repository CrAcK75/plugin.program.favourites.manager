"""The directory lists returned to Kodi."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import xbmc
import xbmcgui
import xbmcplugin

from resources.lib.favmanager.model.item import ContentMode, MediaKind

_CONTENT_TYPES = {ContentMode.MOVIES: "movies", ContentMode.SERIES: "tvshows", ContentMode.MIXED: "videos"}
_MEDIA_TYPES = {MediaKind.MOVIE: "movie", MediaKind.SERIES: "tvshow"}


@dataclass(frozen=True)
class ListEntry:
    """One entry of a list: what to show and the URL that Kodi opens.

    ``year`` is 0 when it is not known; ``menu`` has the labels of the context menu, each with the URL that it runs.
    """

    label: str
    url: str
    is_folder: bool
    icon: str
    fanart: str = ""
    poster: str = ""
    description: str = ""
    media: MediaKind = MediaKind.OTHER
    year: int = 0
    menu: Sequence[tuple[str, str]] = ()


def is_widget() -> bool:
    """Tell whether the list is shown in a widget of the home window."""
    return bool(xbmc.getCondVisibility("Window.IsActive(home)"))


def menu_command(url: str) -> str:
    """Return the context menu command that runs a URL of the addon."""
    return f"RunPlugin({url})"


def _set_video_info(item: xbmcgui.ListItem, entry: ListEntry) -> None:
    """Give an item the video information of its entry, nothing when it has none."""
    media_type = _MEDIA_TYPES.get(entry.media, "")
    if not (media_type or entry.year or entry.description):
        return
    tag = item.getVideoInfoTag()
    tag.setTitle(entry.label)
    tag.setPlot(entry.description)
    if entry.year:
        tag.setYear(entry.year)
    if media_type:
        tag.setMediaType(media_type)
    if entry.media is MediaKind.SERIES:
        # Estuary marks as watched a series whose two numbers of episodes are equal, also when both are missing.
        item.setProperty("WatchedEpisodes", " ")


def show(handle: int, title: str, entries: Iterable[ListEntry], content: ContentMode = ContentMode.AUTO) -> None:
    """Fill a Kodi directory.

    Args:
        handle: Directory handle.
        title: Category shown by the skin.
        entries: The entries, in order.
        content: What the page contains, ``AUTO`` for a plain list. A widget is always a plain list.
    """
    xbmcplugin.setPluginCategory(handle, title)
    widget = is_widget()
    if content in _CONTENT_TYPES and not widget:
        xbmcplugin.setContent(handle, _CONTENT_TYPES[content])
    for entry in entries:
        item = xbmcgui.ListItem(entry.label, offscreen=True)
        art = {"icon": entry.icon, "thumb": entry.icon}
        art.update({key: image for key, image in (("fanart", entry.fanart), ("poster", entry.poster)) if image})
        item.setArt(art)
        if entry.menu:
            item.addContextMenuItems([(label, menu_command(url)) for label, url in entry.menu])
        if entry.description:
            item.setProperty("description", entry.description)
        # A video tag on a favourite of a widget would make Kodi treat it as a video.
        if entry.is_folder or not widget:
            _set_video_info(item, entry)
        xbmcplugin.addDirectoryItem(handle, entry.url, item, isFolder=entry.is_folder)
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
