"""The directory lists returned to Kodi."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import xbmc
import xbmcgui
import xbmcplugin


@dataclass(frozen=True)
class ListEntry:
    """One entry of a list: what to show and the URL that Kodi opens."""

    label: str
    url: str
    is_folder: bool
    icon: str
    fanart: str = ""
    description: str = ""
    menu: Sequence[tuple[str, str]] = ()


def is_widget() -> bool:
    """Tell whether the list is shown in a widget of the home window."""
    return bool(xbmc.getCondVisibility("Window.IsActive(home)"))


def menu_command(url: str) -> str:
    """Return the context menu command that runs a URL of the addon."""
    return f"RunPlugin({url})"


def show(handle: int, title: str, entries: Iterable[ListEntry]) -> None:
    """Fill a Kodi directory.

    Args:
        handle: Directory handle.
        title: Category shown by the skin.
        entries: The entries, in order.
    """
    xbmcplugin.setPluginCategory(handle, title)
    widget = is_widget()
    for entry in entries:
        item = xbmcgui.ListItem(entry.label, offscreen=True)
        art = {"icon": entry.icon, "thumb": entry.icon}
        if entry.fanart:
            art["fanart"] = entry.fanart
        item.setArt(art)
        if entry.menu:
            item.addContextMenuItems(list(entry.menu))
        if entry.description:
            item.setProperty("description", entry.description)
            # A video tag on a favourite of a widget would make Kodi treat it as a video.
            if entry.is_folder or not widget:
                item.getVideoInfoTag().setPlot(entry.description)
        xbmcplugin.addDirectoryItem(handle, entry.url, item, isFolder=entry.is_folder)
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
