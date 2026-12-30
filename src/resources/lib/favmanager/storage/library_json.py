"""JSON format of the library file."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import fields
from enum import Enum

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.model.item import ContentMode, Item, Kind, MediaKind, SortMode
from resources.lib.favmanager.model.library import Library

# Version 2 added the hidden items and the trash, version 3 the kind and the year of the favourites and the content of the
# folders. The files of the older versions are still read.
SCHEMA_VERSION = 3

_ALWAYS = ("id", "kind", "parent", "stamps")
_TEXT_FIELDS = ("parent", "position", "name", "command", "icon", "fanart", "colour", "description")
_FLAGS = ("hidden", "deleted")
_DEFAULTS = Item(id="", kind=Kind.FOLDER)


def dump_library(library: Library) -> bytes:
    """Write a library in the format of the library file.

    Args:
        library: The library.

    Returns:
        The UTF-8 bytes of the document.
    """
    return json.dumps(dump_items(library.items()), ensure_ascii=False, indent=1).encode("utf-8")


def dump_items(items: Iterable[Item]) -> dict[str, object]:
    """Return the JSON object of some items, with the version of the format."""
    return {"schema": SCHEMA_VERSION, "items": [_dump_item(item) for item in items]}


def load_items(data: bytes) -> list[Item]:
    """Read the items of a library file.

    Args:
        data: The content of the file.

    Returns:
        The items.

    Raises:
        AddonError: ``LIBRARY_TOO_NEW`` for a newer schema, ``LIBRARY_UNREADABLE`` for invalid content.
    """
    try:
        document = parse_json(data.decode("utf-8"))
    except ValueError as error:
        raise _unreadable(f"invalid JSON: {error}") from error
    return parse_items(document)


def parse_items(document: object) -> list[Item]:
    """Read the items of a JSON object written by ``dump_items``.

    Args:
        document: The decoded JSON.

    Returns:
        The items.

    Raises:
        AddonError: ``LIBRARY_TOO_NEW`` for a newer schema, ``LIBRARY_UNREADABLE`` for invalid content.
    """
    if not isinstance(document, dict):
        raise _unreadable("the document is not an object")
    schema = document.get("schema")
    if not isinstance(schema, int) or isinstance(schema, bool):
        raise _unreadable("missing or invalid schema")
    if schema > SCHEMA_VERSION:
        raise AddonError(ErrorCode.LIBRARY_TOO_NEW, f"schema {schema}")
    entries = document.get("items")
    if not isinstance(entries, list):
        raise _unreadable("items is not a list")
    items = [_load_item(entry) for entry in entries]
    if len({item.id for item in items}) != len(items):
        raise _unreadable("duplicate item id")
    return items


def _dump_item(item: Item) -> dict[str, object]:
    """Turn an item into its JSON object, omitting the default values."""
    result: dict[str, object] = {}
    for field in fields(Item):
        value = getattr(item, field.name)
        if field.name not in _ALWAYS and value == getattr(_DEFAULTS, field.name):
            continue
        if isinstance(value, Enum):
            value = value.value
        elif field.name == "stamps":
            value = dict(value)
        result[field.name] = value
    return result


def _load_item(entry: object) -> Item:
    """Validate a JSON object and turn it into an item, ignoring unknown keys."""
    if not isinstance(entry, dict):
        raise _unreadable("item is not an object")
    item_id = entry.get("id")
    if not isinstance(item_id, str) or not item_id:
        raise _unreadable("item without id")
    values = {name: entry[name] for name in _TEXT_FIELDS if name in entry}
    if not all(isinstance(value, str) for value in values.values()):
        raise _unreadable(f"text field of {item_id} is not a text")
    flags = {name: entry[name] for name in _FLAGS if name in entry}
    if not all(isinstance(value, bool) for value in flags.values()):
        raise _unreadable(f"flag of {item_id} is not true or false")
    year = entry.get("year", 0)
    if not _is_int(year) or year < 0:
        raise _unreadable(f"invalid year of {item_id}")
    stamps = entry.get("stamps", {})
    if not isinstance(stamps, dict) or not all(_is_int(value) for value in stamps.values()):
        raise _unreadable(f"invalid stamps of {item_id}")
    try:
        kind = Kind(entry.get("kind"))
        media = MediaKind(entry.get("media", MediaKind.OTHER.value))
        sort = SortMode(entry.get("sort", SortMode.MANUAL.value))
        content = ContentMode(entry.get("content", ContentMode.AUTO.value))
    except ValueError as error:
        raise _unreadable(f"{item_id}: {error}") from error
    return Item(id=item_id, kind=kind, media=media, year=year, sort=sort, content=content, stamps=stamps, **values, **flags)


def _is_int(value: object) -> bool:
    """Tell whether a JSON value is an integer (booleans excluded)."""
    return isinstance(value, int) and not isinstance(value, bool)


def _unreadable(reason: str) -> AddonError:
    """Create the error of invalid content."""
    return AddonError(ErrorCode.LIBRARY_UNREADABLE, reason)
