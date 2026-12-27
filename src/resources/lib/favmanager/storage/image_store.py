"""Images of folders and favourites, stored by the digest of their content."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.storage.atomic_file import read_bytes, write_bytes

PREFIX = "image:"
EXTENSIONS = ("png", "jpg", "jpeg", "gif", "webp", "bmp")
MAX_BYTES = 10 * 1024 * 1024
REFERENCE_PATTERN = re.compile(r"image:([0-9a-f]{64}\.[a-z]{3,4})")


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
        if not path.exists():
            write_bytes(path, data)
        return PREFIX + name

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
