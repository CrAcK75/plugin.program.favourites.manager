"""The only interface of the folders outside the addon: local, Samba, NFS, FTP and FTPS."""

from __future__ import annotations

import contextlib
import uuid
from collections.abc import Iterator
from typing import Protocol

from resources.lib.favmanager.core.errors import AddonError, ErrorCode

PARTIAL_SUFFIX = ".part"


class RemoteFolder(Protocol):
    """One folder that contains files. The names have no path separators.

    Every method raises ``AddonError``: ``REMOTE_UNREACHABLE`` when the folder cannot be reached and ``REMOTE_REFUSED``
    when an operation is refused. A folder that cannot be reached is never reported as an empty one.
    """

    def list_files(self) -> list[str]:
        """Return the names of the files; a server that does not tell them apart may add those of the folders."""
        ...

    def read(self, name: str) -> bytes:
        """Return the content of a file, raising ``REMOTE_FILE_MISSING`` when it does not exist."""
        ...

    def write(self, name: str, data: bytes) -> None:
        """Create or overwrite a file. An interruption can leave a part of it: see ``write_safely``."""
        ...

    def delete(self, name: str) -> None:
        """Delete a file, raising ``REMOTE_FILE_MISSING`` when it does not exist."""
        ...

    def rename(self, name: str, new_name: str) -> None:
        """Rename a file, replacing the one that already has the new name."""
        ...

    def close(self) -> None:
        """Release the connection. It never fails."""
        ...


def write_safely(folder: RemoteFolder, name: str, data: bytes, previous: str = "") -> None:
    """Write a file under a temporary name and rename it when it is complete.

    The temporary name is different every time, because two devices can write the same file together.

    Args:
        folder: Where to write.
        name: Final name.
        data: The content.
        previous: Name that the replaced file takes. An interruption can then leave only that one.

    Raises:
        AddonError: If the file cannot be written; a file with the final name is always complete.
    """
    partial = f"{name}.{uuid.uuid4().hex[:8]}{PARTIAL_SUFFIX}"
    try:
        folder.write(partial, data)
        if previous:
            with _missing_ignored():
                folder.delete(previous)
            with _missing_ignored():
                folder.rename(name, previous)
        folder.rename(partial, name)
    except AddonError:
        with contextlib.suppress(AddonError):
            folder.delete(partial)
        raise


@contextlib.contextmanager
def _missing_ignored() -> Iterator[None]:
    """Accept that the file of an operation does not exist."""
    try:
        yield
    except AddonError as error:
        if error.code is not ErrorCode.REMOTE_FILE_MISSING:
            raise
