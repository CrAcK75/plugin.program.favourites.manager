"""Images chosen by the user: kept by reference when every device has them, otherwise copied into the image store."""

from __future__ import annotations

import re

import xbmcvfs

from resources.lib.favmanager.kodi.library_access import image_store

SHARED_PREFIXES = ("http://", "https://", "resource://", "special://xbmc/", "special://home/addons/", "special://skin/")


def stored_image(path: str) -> str:
    """Return the value to save for an image path.

    Args:
        path: The Kodi path or the name of a skin image.

    Returns:
        The path itself for shared images and plain names, otherwise the reference of the copy.

    Raises:
        AddonError: ``IMAGE_UNREADABLE`` if the file cannot be used.
    """
    if path.lower().startswith(SHARED_PREFIXES) or not re.search(r"[/\\]", path):
        return path
    return copied_image(path)


def copied_image(path: str) -> str:
    """Copy an image into the image store.

    Args:
        path: The Kodi path of the image.

    Returns:
        The reference of the copy.

    Raises:
        AddonError: ``IMAGE_UNREADABLE`` if the file cannot be used.
    """
    with xbmcvfs.File(path) as stream:
        data = bytes(stream.readBytes())
    name = re.split(r"[/\\]", path)[-1]
    extension = name.rsplit(".", 1)[1].lower() if "." in name else ""
    return image_store().add(data, extension)
