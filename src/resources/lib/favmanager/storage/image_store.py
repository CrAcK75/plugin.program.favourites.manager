"""Images of folders and favourites, stored by the digest of their content."""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
from collections.abc import Collection, Iterable
from pathlib import Path

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import Item
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes

PREFIX = "image:"
EXTENSIONS = ("png", "jpg", "jpeg", "gif", "webp", "bmp")
MAX_BYTES = 10 * 1024 * 1024
REFERENCE_PATTERN = re.compile(r"image:([0-9a-f]{64}\.[a-z]{3,4})")
# An image is saved before the favourite that uses it, so a new one is never unused.
UNUSED_SECONDS = 24 * 60 * 60


def image_references(items: Iterable[Item]) -> set[str]:
    """Return the references of the stored images that some items use."""
    return {value for item in items for value in (item.icon, item.fanart) if REFERENCE_PATTERN.fullmatch(value)}


class ImageStore:
    """Images saved in one folder and referred to as ``image:<sha256>.<extension>``.

    Args:
        folder: Folder of the images, created at the first addition.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def add(self, data: bytes, extension: str) -> str:
        """Save an image, once for the same content.

        Args:
            data: Content of the image.
            extension: Lowercase extension, without dot.

        Returns:
            The reference of the image.

        Raises:
            AddonError: ``IMAGE_UNREADABLE`` for empty or too big content or an unsupported extension.
        """
        if not data or len(data) > MAX_BYTES or extension not in EXTENSIONS:
            raise AddonError(ErrorCode.IMAGE_UNREADABLE, f"{len(data)} bytes, extension {extension!r}")
        name = f"{hashlib.sha256(data).hexdigest()}.{extension}"
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / name
        if path.exists():
            # As if it was new: "clean" must not delete it before it is used.
            with contextlib.suppress(OSError):
                os.utime(path)
        else:
            write_bytes(path, data)
        return PREFIX + name

    def add_checked(self, data: bytes, reference: str) -> bool:
        """Save an image received from outside, only if its content is the one that its reference declares.

        Raises:
            AddonError: ``IMAGE_UNREADABLE`` for empty or too big content or an unsupported extension.
        """
        digest, _, extension = reference[len(PREFIX) :].partition(".")
        return hashlib.sha256(data).hexdigest() == digest and self.add(data, extension) == reference

    def contains(self, reference: str) -> bool:
        """Tell whether the image of a reference is stored."""
        match = REFERENCE_PATTERN.fullmatch(reference)
        return bool(match) and (self._folder / match.group(1)).is_file()

    def clean(self, used: Collection[str], now: float) -> int:
        """Delete the images that nobody uses, and the files left by an interrupted writing.

        Args:
            used: The references in use.
            now: Seconds since the epoch.

        Returns:
            How many files were deleted.

        Raises:
            OSError: If a file cannot be deleted.
        """
        if not self._folder.is_dir():
            return 0
        kept = {reference[len(PREFIX) :] for reference in used}
        unused = [path for path in self._folder.iterdir() if path.is_file() and path.name not in kept]
        old = [path for path in unused if now - path.stat().st_mtime > UNUSED_SECONDS]
        for path in old:
            path.unlink()
        return len(old)

    def read(self, reference: str) -> bytes | None:
        """Return the content of a stored image.

        Args:
            reference: A reference of the store.

        Returns:
            The content, None when the reference is not valid or the file cannot be read.
        """
        path = self.resolve(reference)
        if not reference.startswith(PREFIX) or not path:
            return None
        try:
            return read_bytes(Path(path))
        except OSError:
            return None

    def resolve(self, reference: str) -> str:
        """Turn a reference into the path of the file.

        Args:
            reference: A reference of the store or any other Kodi path.

        Returns:
            The path of the stored file; other paths unchanged; empty for an invalid reference.
        """
        if not reference.startswith(PREFIX):
            return reference
        match = REFERENCE_PATTERN.fullmatch(reference)
        return str(self._folder / match.group(1)) if match else ""
