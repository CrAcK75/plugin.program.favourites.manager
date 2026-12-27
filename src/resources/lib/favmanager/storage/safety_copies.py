"""Local copies of the library made before a restore or a synchronization that deletes many items."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes
from resources.lib.favmanager.storage.backup_archive import create_backup
from resources.lib.favmanager.storage.backup_name import BackupFile, backup_name, parse_backups
from resources.lib.favmanager.storage.image_store import ImageStore

FOLDER = "safety"
KEPT_COPIES = 3
# The copies never leave the device: the name and the id in their file names are fixed.
DEVICE_NAME = "safety"
DEVICE_ID = "00000000"


class SafetyCopies:
    """The newest safety copies, in a subfolder of the data folder of the addon.

    Args:
        profile: The data folder of the addon.
    """

    def __init__(self, profile: Path) -> None:
        self._folder = profile / FOLDER

    def list(self) -> list[BackupFile]:
        """Return the copies, newest first."""
        if not self._folder.is_dir():
            return []
        return parse_backups(path.name for path in self._folder.iterdir())

    def read(self, copy: BackupFile) -> bytes:
        """Return the content of a copy, raising ``REMOTE_FILE_MISSING`` when it cannot be read."""
        try:
            return read_bytes(self._folder / copy.name)
        except OSError as error:
            raise AddonError(ErrorCode.REMOTE_FILE_MISSING, str(error)) from error

    def save(self, library: Library, images: ImageStore, now: datetime) -> None:
        """Save a copy and delete the oldest ones. An empty library is not copied.

        Raises:
            OSError: If the copy cannot be written.
        """
        if len(library.items()) == 1:
            return
        self._folder.mkdir(parents=True, exist_ok=True)
        write_bytes(self._folder / backup_name(DEVICE_NAME, DEVICE_ID, now), create_backup(library, images))
        for old in self.list()[KEPT_COPIES:]:
            (self._folder / old.name).unlink()
