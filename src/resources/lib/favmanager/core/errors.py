"""Expected failures of the addon.

The pure layers raise ``AddonError`` with a code; only the user interface turns the code into a localized message.
"""

from __future__ import annotations

from enum import Enum


class ErrorCode(Enum):
    """Kinds of expected failure."""

    LIBRARY_BUSY = "library_busy"
    LIBRARY_UNREADABLE = "library_unreadable"
    LIBRARY_TOO_NEW = "library_too_new"
    ITEM_NOT_FOUND = "item_not_found"
    INVALID_MOVE = "invalid_move"
    IMAGE_UNREADABLE = "image_unreadable"
    KODI_FAVOURITES_UNREADABLE = "kodi_favourites_unreadable"
    LEGACY_FOLDER_UNREADABLE = "legacy_folder_unreadable"


class AddonError(Exception):
    """An expected failure, identified by its code.

    Args:
        code: The kind of failure.
        detail: Technical detail for the log, never shown to the user.
    """

    def __init__(self, code: ErrorCode, detail: str = "") -> None:
        super().__init__(f"{code.value}: {detail}" if detail else code.value)
        self.code = code
        self.detail = detail
