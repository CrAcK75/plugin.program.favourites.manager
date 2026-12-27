"""Stand-in of a destination folder, in memory, that can fail and lets other devices act between two operations."""

from __future__ import annotations

from typing import Callable

from resources.lib.favmanager.core.errors import AddonError, ErrorCode


class MemoryFolder:
    """A ``RemoteFolder`` that never replaces a file with a rename, like the strictest servers.

    ``before`` runs before every operation, with its name and the file: a test uses it to act as another device or to
    interrupt the operation with an error.
    """

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.before: Callable[[str, str], None] = lambda operation, name: None
        self.operations: list[str] = []

    def list_files(self) -> list[str]:
        """Return the names of the files."""
        self._start("list", "")
        return sorted(self.files)

    def read(self, name: str) -> bytes:
        """Return the content of a file."""
        self._start("read", name)
        return self._existing(name)

    def write(self, name: str, data: bytes) -> None:
        """Create or overwrite a file."""
        self._start("write", name)
        self.files[name] = data

    def delete(self, name: str) -> None:
        """Delete a file."""
        self._start("delete", name)
        self._existing(name)
        del self.files[name]

    def rename(self, name: str, new_name: str) -> None:
        """Rename a file, refusing to replace another one."""
        self._start("rename", name)
        data = self._existing(name)
        if new_name in self.files:
            raise AddonError(ErrorCode.REMOTE_REFUSED, f"{new_name} exists")
        self.files[new_name] = data
        del self.files[name]

    def close(self) -> None:
        """Do nothing."""

    def _start(self, operation: str, name: str) -> None:
        """Record an operation and run ``before``, which can run other operations itself."""
        self.operations.append(operation)
        before, self.before = self.before, lambda operation, name: None
        try:
            before(operation, name)
        finally:
            self.before = before

    def _existing(self, name: str) -> bytes:
        """Return the content of a file, raising ``REMOTE_FILE_MISSING`` without it."""
        if name not in self.files:
            raise AddonError(ErrorCode.REMOTE_FILE_MISSING, name)
        return self.files[name]
