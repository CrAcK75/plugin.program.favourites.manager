"""Folders and favourites: the immutable records of the library."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

ROOT_ID = "root"
# Key of the stamps for the pair (parent, position), which always changes as a whole.
PLACE = "place"
VALUE_FIELDS = ("name", "command", "icon", "fanart", "colour", "description", "media", "year", "sort", "content", "hidden", "deleted")


class Kind(Enum):
    """Kinds of item."""

    FOLDER = "folder"
    FAVOURITE = "favourite"


class SortMode(Enum):
    """Order of the content of a folder."""

    MANUAL = "manual"
    NAME = "name"


class MediaKind(Enum):
    """What a favourite is. A season and an episode count as a series."""

    OTHER = "other"
    MOVIE = "movie"
    SERIES = "series"


class ContentMode(Enum):
    """Content of the page of a folder, on which the views offered by Kodi depend."""

    AUTO = "auto"
    MOVIES = "movies"
    SERIES = "series"
    MIXED = "mixed"


@dataclass(frozen=True)
class Item:
    """A folder or a favourite.

    ``colour`` is empty or made of eight lowercase hexadecimal digits (ARGB). ``icon`` and ``fanart`` are Kodi paths or
    references of the image store. ``media`` and ``year``, 0 when unknown, describe a favourite; ``sort`` and ``content``
    belong to a folder. ``hidden`` and ``deleted`` (the item is in the trash) also apply to everything below
    a folder, whose items keep their own values. ``stamps`` maps the names of ``VALUE_FIELDS`` and ``PLACE`` to the UTC
    milliseconds of their last change: the synchronization uses them when two devices change the same field.
    """

    id: str
    kind: Kind
    parent: str = ROOT_ID
    position: str = ""
    name: str = ""
    command: str = ""
    icon: str = ""
    fanart: str = ""
    colour: str = ""
    description: str = ""
    media: MediaKind = MediaKind.OTHER
    year: int = 0
    sort: SortMode = SortMode.MANUAL
    content: ContentMode = ContentMode.AUTO
    hidden: bool = False
    deleted: bool = False
    stamps: Mapping[str, int] = field(default_factory=dict)

    @property
    def is_folder(self) -> bool:
        """Tell whether the item is a folder."""
        return self.kind is Kind.FOLDER
