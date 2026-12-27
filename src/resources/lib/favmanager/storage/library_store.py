"""The library file, its backup copy and the lock between scripts."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from pathlib import Path
from typing import Callable

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes
from resources.lib.favmanager.storage.file_lock import exclusive_lock
from resources.lib.favmanager.storage.library_json import dump_library, load_items

LIBRARY_FILE = "library.json"
BACKUP_FILE = "library.bak.json"
DAMAGED_FILE = "library.damaged.json"
LOCK_FILE = "library.lock"
LOCK_SECONDS = 10.0


class LibraryStore:
    """Reads and writes the library of one folder.

    Args:
        folder: Folder of the files, created at the first change.
        warn: Receives the technical text of a file that cannot be read.
        lock_seconds: Seconds to wait for another script that is changing the library.
    """

    def __init__(self, folder: Path, warn: Callable[[str], None], lock_seconds: float = LOCK_SECONDS) -> None:
        self._folder = folder
        self._warn = warn
        self._lock_seconds = lock_seconds

    def load(self) -> Library:
        """Read the library, falling back to the backup copy.

        Returns:
            The library, empty when there are no files.

        Raises:
            AddonError: ``LIBRARY_UNREADABLE`` if no file can be read, ``LIBRARY_TOO_NEW`` for a newer format.
        """
        failed = False
        for name in (LIBRARY_FILE, BACKUP_FILE):
            try:
                return Library(load_items(read_bytes(self._folder / name)))
            except FileNotFoundError:
                continue
            except OSError as error:
                self._warn(f"Cannot read {name}: {error}")
            except AddonError as error:
                if error.code is not ErrorCode.LIBRARY_UNREADABLE:
                    raise
                self._warn(f"Cannot read {name}: {error.detail}")
            failed = True
        if failed:
            raise AddonError(ErrorCode.LIBRARY_UNREADABLE, str(self._folder))
        return Library()

    def is_intact(self) -> bool:
        """Tell whether the library file itself can be read.

        Otherwise ``load`` returns an older content or an empty one, and what is missing was not removed by the user.
        """
        try:
            load_items(read_bytes(self._folder / LIBRARY_FILE))
        except (OSError, AddonError):
            return False
        return True

    def fingerprint(self) -> tuple[int, int]:
        """Return a value that changes when the library file is written, without reading it."""
        try:
            status = (self._folder / LIBRARY_FILE).stat()
        except OSError:
            return 0, 0
        return status.st_mtime_ns, status.st_size

    @contextlib.contextmanager
    def edit(self, recover: bool = False) -> Iterator[Library]:
        """Lock the library, yield it and save it if it changed or if it comes from the copy.

        An exception raised inside the ``with`` block leaves the files unchanged.

        Args:
            recover: True to start from an empty library when the files cannot be read; the damaged file is kept.

        Raises:
            AddonError: ``LIBRARY_BUSY`` if the lock is taken or the files cannot be written.
        """
        with self._locked():
            library, before = self._load_for_edit(recover)
            yield library
            after = dump_library(library)
            if after != before:
                try:
                    self._save(after)
                except OSError as error:
                    raise AddonError(ErrorCode.LIBRARY_BUSY, str(error)) from error

    def _load_for_edit(self, recover: bool) -> tuple[Library, bytes]:
        """Return the library to change and the content of its file, empty when the file must be written again."""
        try:
            library = self.load()
        except AddonError as error:
            if not recover or error.code is not ErrorCode.LIBRARY_UNREADABLE:
                raise
            return Library(), b""
        comes_from_copy = not self.is_intact() and (self._folder / BACKUP_FILE).exists()
        return library, b"" if comes_from_copy else dump_library(library)

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        """Hold the lock of the library, turning the failures to take it into ``LIBRARY_BUSY``."""
        lock = exclusive_lock(self._folder / LOCK_FILE, self._lock_seconds)
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            lock.__enter__()
        except OSError as error:
            raise AddonError(ErrorCode.LIBRARY_BUSY, str(error)) from error
        try:
            yield
        finally:
            lock.__exit__(None, None, None)

    def _save(self, data: bytes) -> None:
        """Keep a copy of the current file, then replace it."""
        path = self._folder / LIBRARY_FILE
        try:
            current = read_bytes(path)
        except FileNotFoundError:
            current = None
        if current is not None:
            write_bytes(self._folder / self._copy_name(current), current)
        write_bytes(path, data)

    @staticmethod
    def _copy_name(data: bytes) -> str:
        """Choose where to keep the current content: a damaged file never replaces the good backup."""
        try:
            load_items(data)
        except AddonError:
            return DAMAGED_FILE
        return BACKUP_FILE
