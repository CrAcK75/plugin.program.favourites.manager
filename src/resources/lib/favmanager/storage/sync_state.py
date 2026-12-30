"""What this device remembers between two synchronizations, kept in the data folder of the addon."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes
from resources.lib.favmanager.storage.shared_document import SharedDocument, dump_document, load_document

BASE_FILE = "sync-base.json"
PREVIOUS_BASE_FILE = "sync-base.previous.json"
LEFTOVERS_FILE = "sync-leftovers.json"
DAY_SECONDS = 24 * 60 * 60


class SyncState:
    """The last two synchronized documents and the files of the destination that nobody uses.

    Unreadable files count as missing ones.

    Args:
        folder: The data folder of the addon.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def base_of(self, shared: SharedDocument) -> SharedDocument | None:
        """Return the last synchronized document that a shared one comes from.

        It is the one before the last when another device wrote over the last one without having read it.

        Args:
            shared: The document read from the destination.

        Returns:
            The common version, None when it is not known.
        """
        for name in (BASE_FILE, PREVIOUS_BASE_FILE):
            base = self._load(name)
            if base and base.id in shared.history:
                return base
        return None

    def save_base(self, document: SharedDocument) -> None:
        """Remember the last synchronized document, and the one before it.

        Raises:
            OSError: If the files cannot be written.
        """
        last = self._load(BASE_FILE)
        if last and last.id == document.id:
            return
        if last:
            write_bytes(self._folder / PREVIOUS_BASE_FILE, dump_document(last))
        write_bytes(self._folder / BASE_FILE, dump_document(document))

    def cleaning_is_due(self, now: float) -> bool:
        """Tell whether the destination was last cleaned more than one day ago.

        Args:
            now: Seconds since the epoch on this device.
        """
        cleaned = self._leftovers().get("")
        return cleaned is None or not 0 <= now - cleaned < DAY_SECONDS

    def abandoned(self, unused: Iterable[str], now: float) -> list[str]:
        """Record the files that nobody uses now, and return those already unused one day ago.

        A new file can belong to a device that has not finished its synchronization yet. The destination has no reliable
        dates, so each device counts the time from when it first saw the file.

        Args:
            unused: Names of the unused files.
            now: Seconds since the epoch on this device.

        Returns:
            The names of the files to delete.

        Raises:
            OSError: If the state cannot be written.
        """
        before = self._leftovers()
        seen = {name: min(before.get(name, now), now) for name in unused}
        write_bytes(self._folder / LEFTOVERS_FILE, json.dumps({**seen, "": now}, indent=1).encode("utf-8"))
        return sorted(name for name, first in seen.items() if now - first >= DAY_SECONDS)

    def _load(self, name: str) -> SharedDocument | None:
        """Read one of the synchronized documents, None when it cannot be read."""
        try:
            return load_document(read_bytes(self._folder / name))
        except (OSError, AddonError):
            return None

    def _leftovers(self) -> dict[str, float]:
        """Return when each unused file was first seen; the empty name is the time of the last cleaning."""
        try:
            values = parse_json(read_bytes(self._folder / LEFTOVERS_FILE).decode("utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(values, dict):
            return {}
        return {name: float(value) for name, value in values.items() if isinstance(value, (int, float))}
