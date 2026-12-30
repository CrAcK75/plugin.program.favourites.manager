"""The folders that an addon proposes for its items, in the property ``favourites.folders`` of a list item."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from resources.lib.favmanager.core.json_text import parse_json

PROPERTY = "favourites.folders"
MAX_TEXT = 8192
MAX_FOLDERS = 20
MAX_KEY = 64
MAX_NAME = 100
# Control characters and halves of a surrogate pair, which cannot be saved.
_REFUSED_CATEGORIES = frozenset({"Cc", "Cs"})


@dataclass(frozen=True)
class ProposedFolder:
    """A folder proposed by an addon: ``key`` never changes, ``name`` is used only to create the folder."""

    key: str
    name: str


def parse_proposed_folders(text: str) -> tuple[ProposedFolder, ...]:
    """Read the value of the property. It comes from another addon: what is not valid is ignored.

    Args:
        text: A JSON list of objects with the texts ``id`` and ``name``, the recommended folder first.

    Returns:
        The valid folders among the first ``MAX_FOLDERS``, in their order and without repeated ids.
    """
    if not text or len(text) > MAX_TEXT:
        return ()
    try:
        entries = parse_json(text)
    except ValueError:
        return ()
    if not isinstance(entries, list):
        return ()
    folders: dict[str, ProposedFolder] = {}
    for entry in entries[:MAX_FOLDERS]:
        if not isinstance(entry, dict):
            continue
        key, name = entry.get("id"), entry.get("name")
        if not isinstance(key, str) or not isinstance(name, str):
            continue
        name = " ".join(name.split())
        if _is_valid(key, MAX_KEY) and _is_valid(name, MAX_NAME):
            folders.setdefault(key, ProposedFolder(key, name))
    return tuple(folders.values())


def _is_valid(text: str, limit: int) -> bool:
    """Tell whether a text is not empty, not too long and can be saved."""
    return 0 < len(text) <= limit and not any(unicodedata.category(char) in _REFUSED_CATEGORIES for char in text)
