"""Folder read and written through Kodi: local, Samba (``smb://``) or NFS (``nfs://``)."""

from __future__ import annotations

import xbmcvfs

from resources.lib.favmanager.core.errors import AddonError, ErrorCode


class VfsFolder:
    """An existing folder. It is never created: a missing one is a disk or a share that is not available.

    The functions of Kodi report a failure with an empty or false result, so every operation checks the folder first
    and its own result afterwards. The path can contain credentials: it is never written in the errors.

    Args:
        path: Kodi path of the folder.
        listing_suffix: What to add to the path only to list the files.

    Raises:
        AddonError: ``REMOTE_UNREACHABLE`` if the folder does not exist.
    """

    def __init__(self, path: str, listing_suffix: str = "") -> None:
        separator = "\\" if "\\" in path and "/" not in path else "/"
        self._root = path.rstrip("/\\") + separator
        self._listed = self._root + listing_suffix
        self._check()

    def list_files(self) -> list[str]:
        """Return the names of the files."""
        self._check()
        _, files = xbmcvfs.listdir(self._listed)
        if not files:
            # An empty result is also the answer of a share lost in the meantime.
            self._check()
        return list(files)

    def read(self, name: str) -> bytes:
        """Return the content of a file; an empty file counts as unreadable."""
        self._require(name)
        with xbmcvfs.File(self._root + name) as stream:
            size = stream.size()
            data = bytes(stream.readBytes())
        if not data or len(data) != size:
            raise AddonError(ErrorCode.REMOTE_UNREACHABLE, f"{name}: read {len(data)} bytes of {size}")
        return data

    def write(self, name: str, data: bytes) -> None:
        """Create or overwrite a file, then check its size."""
        self._check()
        with xbmcvfs.File(self._root + name, "w") as stream:
            written = stream.write(bytearray(data))
        if not written:
            raise AddonError(ErrorCode.REMOTE_REFUSED, f"{name}: cannot write")
        with xbmcvfs.File(self._root + name) as stream:
            size = stream.size()
        if size != len(data):
            raise AddonError(ErrorCode.REMOTE_REFUSED, f"{name}: written {size} bytes of {len(data)}")

    def delete(self, name: str) -> None:
        """Delete a file."""
        self._require(name)
        if not xbmcvfs.delete(self._root + name):
            raise AddonError(ErrorCode.REMOTE_REFUSED, f"{name}: cannot delete")

    def rename(self, name: str, new_name: str) -> None:
        """Rename a file; on Windows Kodi does not replace a file, so the old one is deleted first."""
        self._require(name)
        if xbmcvfs.exists(self._root + new_name):
            self.delete(new_name)
        if not xbmcvfs.rename(self._root + name, self._root + new_name):
            raise AddonError(ErrorCode.REMOTE_REFUSED, f"{name}: cannot rename")

    def close(self) -> None:
        """Do nothing: Kodi manages the connections."""

    def _check(self) -> None:
        """Raise ``REMOTE_UNREACHABLE`` when the folder is not available."""
        if not xbmcvfs.exists(self._root):
            raise AddonError(ErrorCode.REMOTE_UNREACHABLE, "folder not available")

    def _require(self, name: str) -> None:
        """Raise ``REMOTE_FILE_MISSING`` when a file does not exist in an available folder."""
        self._check()
        if not xbmcvfs.exists(self._root + name):
            self._check()
            raise AddonError(ErrorCode.REMOTE_FILE_MISSING, name)
