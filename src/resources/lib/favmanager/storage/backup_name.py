"""Names of the backup files: they tell the device and the local time, so no file has to be opened to list them."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

PREFIX = "favourites-manager"
STAMP_FORMAT = "%Y%m%d-%H%M%S"
MAX_DEVICE_NAME = 40
DEFAULT_DEVICE_NAME = "kodi"
_PATTERN = re.compile(PREFIX + r"_([A-Za-z0-9-]{1,40})_([0-9a-f]{8})_(\d{8}-\d{6})\.zip")
_PARTIAL = re.compile(r"(.+\.zip)(?:\.[0-9a-f]{8})?\.part")


@dataclass(frozen=True)
class BackupFile:
    """What the name of a backup file tells."""

    name: str
    device_name: str
    device_id: str
    moment: datetime


def backup_name(device_name: str, device_id: str, moment: datetime) -> str:
    """Return the name of a new backup file.

    Args:
        device_name: Name of the device, reduced to ASCII letters, digits and hyphens.
        device_id: Eight hexadecimal digits that identify the device.
        moment: Local time of the backup.

    Returns:
        The name.
    """
    ascii_name = unicodedata.normalize("NFKD", device_name).encode("ascii", "ignore").decode("ascii")
    safe = re.sub(r"[^A-Za-z0-9]+", "-", ascii_name)[:MAX_DEVICE_NAME].strip("-") or DEFAULT_DEVICE_NAME
    return f"{PREFIX}_{safe}_{device_id}_{moment.strftime(STAMP_FORMAT)}.zip"


def parse_backups(names: Iterable[str]) -> list[BackupFile]:
    """Return the backups among the files of a folder, newest first; the other files are ignored."""
    result = []
    for name in names:
        match = _PATTERN.fullmatch(name)
        if match:
            try:
                moment = datetime.strptime(match.group(3), STAMP_FORMAT)
            except ValueError:
                continue
            result.append(BackupFile(name, match.group(1), match.group(2), moment))
    return sorted(result, key=lambda backup: (backup.moment, backup.name), reverse=True)


def outdated(backups: Iterable[BackupFile], device_id: str, keep: int) -> list[BackupFile]:
    """Return the backups of a device beyond the newest ones.

    Args:
        backups: The backups, newest first.
        device_id: The device; the backups of the others are never returned.
        keep: How many to keep.

    Returns:
        The backups to delete.
    """
    return [backup for backup in backups if backup.device_id == device_id][keep:]


def abandoned_partials(names: Iterable[str], device_id: str, now: datetime) -> list[str]:
    """Return the incomplete files that an interrupted backup of a device left more than one day ago.

    Args:
        names: The names of the files of the folder.
        device_id: The device; the files of the others are never returned.
        now: Local time.

    Returns:
        The names of the files to delete.
    """
    result = []
    for name in names:
        match = _PARTIAL.fullmatch(name)
        for backup in parse_backups([match.group(1)] if match else []):
            if backup.device_id == device_id and backup.moment < now - timedelta(days=1):
                result.append(name)
    return result


def exists_for_day(backups: Iterable[BackupFile], device_id: str, day: date) -> bool:
    """Tell whether a device already has a backup of a day."""
    return any(backup.device_id == device_id and backup.moment.date() == day for backup in backups)
