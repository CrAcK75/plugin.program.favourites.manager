"""The library and the images of the addon data folder, and the texts of the errors."""

from __future__ import annotations

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, strings
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.library_store import LibraryStore

IMAGES_FOLDER = "images"
ERROR_STRINGS: dict[ErrorCode, int] = {code: getattr(strings, f"ERROR_{code.name}") for code in ErrorCode}


def library_store() -> LibraryStore:
    """Return the store of the library of this profile."""
    return LibraryStore(addon.profile_dir(), _warn)


def image_store() -> ImageStore:
    """Return the store of the images of this profile."""
    return ImageStore(addon.profile_dir() / IMAGES_FOLDER)


def error_text(error: AddonError) -> str:
    """Return the localized text of an expected failure."""
    return addon.get_string(ERROR_STRINGS[error.code])


def _warn(text: str) -> None:
    """Write a warning of the storage to the Kodi log."""
    addon.log("%s", text, level=xbmc.LOGWARNING)
