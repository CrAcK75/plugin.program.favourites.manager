"""The document with the favourites of every device: its versions and its JSON format."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.model.item import Item
from resources.lib.favmanager.storage.library_json import dump_items, parse_items

# Format 2 came with version 3 of the library. The documents of format 1 are still read.
FORMAT = 2
# A device that missed more versions than these joins its favourites with the shared ones, without removing any.
HISTORY_LENGTH = 500
_VERSION_ID = re.compile(r"[0-9a-f]{12}")


@dataclass(frozen=True)
class SharedDocument:
    """One version of the shared favourites.

    ``history`` has the ids of the last versions, this one at the end. A device that finds its last version there knows
    that this document comes from it; otherwise another device wrote over that version without having read it.
    """

    revision: int
    history: tuple[str, ...]
    items: list[Item]

    @property
    def id(self) -> str:
        """Return the id of this version."""
        return self.history[-1]


def next_version(previous: SharedDocument | None, items: Iterable[Item]) -> SharedDocument:
    """Create a new version of the document.

    Args:
        previous: The version that the items come from, None for a new document.
        items: The new content.

    Returns:
        The new version, with a random id.
    """
    revision, history = (previous.revision, previous.history) if previous else (0, ())
    return SharedDocument(revision + 1, (*history, uuid.uuid4().hex[:12])[-HISTORY_LENGTH:], list(items))


def dump_document(document: SharedDocument) -> bytes:
    """Return the UTF-8 bytes of a document."""
    data = {
        "format": FORMAT,
        "revision": document.revision,
        "history": document.history,
        "library": dump_items(document.items),
    }
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def load_document(data: bytes) -> SharedDocument:
    """Read a document.

    Args:
        data: The content of the file.

    Returns:
        The document.

    Raises:
        AddonError: ``SYNC_TOO_NEW`` if a newer version of the addon wrote it, ``SYNC_DAMAGED`` for invalid content.
    """
    try:
        document = parse_json(data.decode("utf-8"))
    except ValueError as error:
        raise AddonError(ErrorCode.SYNC_DAMAGED, f"{len(data)} bytes, {type(error).__name__}") from error
    if not isinstance(document, dict) or not _count(document.get("format")):
        raise AddonError(ErrorCode.SYNC_DAMAGED, "not a shared document")
    if document["format"] > FORMAT:
        raise AddonError(ErrorCode.SYNC_TOO_NEW, f"format {document['format']}")
    revision, history = _count(document.get("revision")), document.get("history")
    if not revision or not isinstance(history, list) or not history:
        raise AddonError(ErrorCode.SYNC_DAMAGED, "missing revision or history")
    if not all(isinstance(entry, str) and _VERSION_ID.fullmatch(entry) for entry in history):
        raise AddonError(ErrorCode.SYNC_DAMAGED, "invalid history")
    try:
        items = parse_items(document.get("library"))
    except AddonError as error:
        too_new = error.code is ErrorCode.LIBRARY_TOO_NEW
        raise AddonError(ErrorCode.SYNC_TOO_NEW if too_new else ErrorCode.SYNC_DAMAGED, error.detail) from error
    return SharedDocument(revision, tuple(history), items)


def _count(value: object) -> int:
    """Return a JSON value when it is a positive integer, otherwise 0."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0
