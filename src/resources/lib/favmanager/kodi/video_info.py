"""What Kodi knows about the film, the series or the video of a list item."""

from __future__ import annotations

from dataclasses import dataclass

import xbmcgui

from resources.lib.favmanager.model.item import MediaKind

_KINDS = {"movie": MediaKind.MOVIE, "tvshow": MediaKind.SERIES, "season": MediaKind.SERIES, "episode": MediaKind.SERIES}


@dataclass(frozen=True)
class VideoInfo:
    """Kind, year and plot of a video; the year is 0 and the plot is empty when they are not known."""

    media: MediaKind = MediaKind.OTHER
    year: int = 0
    plot: str = ""


NO_VIDEO = VideoInfo()


def read_video_info(item: xbmcgui.ListItem) -> VideoInfo:
    """Read the video information of an item.

    Call it only for a video: Kodi gives an empty video tag to an item that has none, then treats it as a video.

    Args:
        item: The item, of any addon or of the library of Kodi.

    Returns:
        The information.
    """
    tag = item.getVideoInfoTag()
    media = _KINDS.get(tag.getMediaType().lower(), MediaKind.OTHER)
    return VideoInfo(media, max(tag.getYear(), 0), tag.getPlot().strip())
