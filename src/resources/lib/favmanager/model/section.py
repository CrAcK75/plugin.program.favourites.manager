"""Sections: the folders of the root that collect the favourites of one addon each."""

from __future__ import annotations

import re
import uuid

# Never change it: every device must give the same id to the section of the same addon.
_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "plugin://plugin.program.favourites.manager/addon/")
_KINDS = frozenset(
    {"plugin", "script", "module", "service", "context", "resource", "video", "audio", "image", "program", "game"}
)


def section_id(addon_id: str) -> str:
    """Return the item id of the section of an addon, the same on every device."""
    return str(uuid.uuid5(_NAMESPACE, addon_id.lower()))


def name_from_id(addon_id: str) -> str:
    """Return a readable name for an addon that is not installed.

    Args:
        addon_id: Id of the addon, for example ``plugin.video.some-name``.

    Returns:
        The id without the parts that tell its kind and with spaces between the words, for example ``Some Name``.
    """
    parts = addon_id.split(".")
    while len(parts) > 1 and parts[0].lower() in _KINDS:
        parts.pop(0)
    words = [word for word in re.split(r"[._-]+", ".".join(parts)) if word]
    return " ".join(word[0].upper() + word[1:] for word in words) or addon_id
