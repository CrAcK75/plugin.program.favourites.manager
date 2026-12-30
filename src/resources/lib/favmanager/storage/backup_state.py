"""Identity of the device and progress of the daily backup, kept in the data folder of the addon."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes

STATE_FILE = "backup-state.json"
RETRY_SECONDS = 30 * 60
_DEVICE_ID = re.compile(r"[0-9a-f]{8}")


class BackupState:
    """What the addon remembers between two backups. An unreadable file counts as an empty one.

    Args:
        folder: The data folder of the addon.
    """

    def __init__(self, folder: Path) -> None:
        self._path = folder / STATE_FILE
        try:
            values = parse_json(read_bytes(self._path).decode("utf-8"))
        except (OSError, ValueError):
            values = {}
        self._values: dict[str, object] = values if isinstance(values, dict) else {}

    def device_id(self) -> str:
        """Return the id of this device, created at the first use.

        Raises:
            OSError: If a new id cannot be saved.
        """
        value = self._values.get("device")
        if isinstance(value, str) and _DEVICE_ID.fullmatch(value):
            return value
        created = uuid.uuid4().hex[:8]
        self._save(device=created)
        return created

    def is_due(self, now: datetime) -> bool:
        """Tell whether to try the daily backup: not done today and not tried in the last half hour."""
        if self._values.get("done") == now.date().isoformat():
            return False
        tried = self._values.get("tried")
        return not isinstance(tried, (int, float)) or not 0 <= now.timestamp() - tried < RETRY_SECONDS

    def record_attempt(self, now: datetime) -> None:
        """Remember when the daily backup was tried."""
        self._save(tried=int(now.timestamp()))

    def record_done(self, now: datetime) -> None:
        """Remember that the backup of today exists."""
        self._save(done=now.date().isoformat())

    def record_failure(self, now: datetime) -> bool:
        """Remember a failure of the daily backup.

        Returns:
            True for the first failure of the day, the only one to show.
        """
        today = now.date().isoformat()
        first = self._values.get("failed") != today
        self._save(failed=today)
        return first

    def _save(self, **changes: object) -> None:
        """Change some values and write the file."""
        self._values.update(changes)
        write_bytes(self._path, json.dumps(self._values, indent=1).encode("utf-8"))
