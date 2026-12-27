"""The zip of a backup: the library and the images it uses, never the settings."""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
import zlib
from collections.abc import Iterator

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import Item
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.image_store import MAX_BYTES, PREFIX, ImageStore
from resources.lib.favmanager.storage.library_json import dump_library, load_items

LIBRARY_ENTRY = "library.json"
MAX_LIBRARY_BYTES = 64 * 1024 * 1024
IMAGE_ENTRY = re.compile(r"images/([0-9a-f]{64})\.(png|jpg|jpeg|gif|webp|bmp)")
ENCRYPTED_FLAG = 0x1


def create_backup(library: Library, images: ImageStore) -> bytes:
    """Create the zip of a library.

    Args:
        library: The library.
        images: The store of its images. An image that is no longer there is left out.

    Returns:
        The content of the zip.
    """
    references = {value for item in library.items() for value in (item.icon, item.fanart) if value.startswith(PREFIX)}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(LIBRARY_ENTRY, dump_library(library), zipfile.ZIP_DEFLATED)
        for reference in sorted(references):
            data = images.read(reference)
            if data is not None:
                # The images are already compressed.
                archive.writestr(f"images/{reference[len(PREFIX) :]}", data, zipfile.ZIP_STORED)
    return buffer.getvalue()


class BackupArchive:
    """A backup, checked completely when it is opened.

    Args:
        data: The content of the zip.

    Raises:
        AddonError: ``LIBRARY_TOO_NEW`` if a newer version made it, ``BACKUP_INVALID`` for any other problem.
    """

    def __init__(self, data: bytes) -> None:
        try:
            self._archive = zipfile.ZipFile(io.BytesIO(data))
        except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as error:
            raise _invalid(str(error)) from error
        self._entries = {entry.filename: entry for entry in self._archive.infolist()}
        if LIBRARY_ENTRY not in self._entries:
            raise _invalid(f"{LIBRARY_ENTRY} is missing")
        try:
            self.items: list[Item] = load_items(self._read(LIBRARY_ENTRY, MAX_LIBRARY_BYTES))
        except AddonError as error:
            if error.code is ErrorCode.LIBRARY_UNREADABLE:
                raise _invalid(error.detail) from error
            raise
        if len(self._entries) != len(self._archive.infolist()):
            raise _invalid("duplicate file name")
        for name in self._entries:
            if name != LIBRARY_ENTRY and not IMAGE_ENTRY.fullmatch(name):
                raise _invalid(f"unexpected file {name!r}")
        for _ in self.images():
            pass

    def images(self) -> Iterator[tuple[bytes, str]]:
        """Yield the (content, extension) of each image, one at a time to save memory.

        Raises:
            AddonError: ``BACKUP_INVALID`` if the content does not match the name.
        """
        for name in self._entries:
            match = IMAGE_ENTRY.fullmatch(name)
            if match:
                data = self._read(name, MAX_BYTES)
                if not data or hashlib.sha256(data).hexdigest() != match.group(1):
                    raise _invalid(f"damaged image {name}")
                yield data, match.group(2)

    def _read(self, name: str, limit: int) -> bytes:
        """Return the content of a file of the zip, refusing the ones that are too big or cannot be read."""
        entry = self._entries[name]
        if entry.file_size > limit or entry.flag_bits & ENCRYPTED_FLAG:
            raise _invalid(f"{name}: too big or encrypted")
        if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise _invalid(f"{name}: unsupported compression")
        try:
            return self._archive.read(entry)
        except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, RuntimeError) as error:
            raise _invalid(f"{name}: {error}") from error


def _invalid(reason: str) -> AddonError:
    """Create the error of a zip that is not a valid backup."""
    return AddonError(ErrorCode.BACKUP_INVALID, reason)
