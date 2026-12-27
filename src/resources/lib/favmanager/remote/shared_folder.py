"""The favourites of every device in the destination folder: the shared document and the images.

They stay beside the backups, so there is only one destination to choose. Every file starts with ``PREFIX``.
"""

from __future__ import annotations

import re
from collections.abc import Collection

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.remote.remote_folder import PARTIAL_SUFFIX, RemoteFolder, write_safely
from resources.lib.favmanager.storage import image_store
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.shared_document import SharedDocument, dump_document, load_document
from resources.lib.favmanager.storage.sync_state import SyncState

PREFIX = "favourites-manager-sync"
DOCUMENT = f"{PREFIX}.json"
PREVIOUS = f"{PREFIX}.previous.json"
_IMAGE = re.compile(re.escape(PREFIX) + r"-([0-9a-f]{64}\.[a-z]{3,4})")


class SharedFolder:
    """The shared files of a folder.

    Every method raises the errors of ``RemoteFolder`` when the folder cannot be used.

    Args:
        folder: The open folder.
    """

    def __init__(self, folder: RemoteFolder) -> None:
        self._folder = folder

    def read_document(self) -> SharedDocument | None:
        """Return the shared document, from its previous version when an interruption left only that one.

        Returns:
            The document, None when the folder surely has neither of them.

        Raises:
            AddonError: ``SYNC_DAMAGED`` or ``SYNC_TOO_NEW`` for a file that cannot be used.
        """
        for name in (DOCUMENT, PREVIOUS):
            try:
                return load_document(self._folder.read(name))
            except AddonError as error:
                if error.code is not ErrorCode.REMOTE_FILE_MISSING:
                    raise
        return None

    def write_document(self, document: SharedDocument) -> None:
        """Replace the shared document, keeping its previous version."""
        write_safely(self._folder, DOCUMENT, dump_document(document), PREVIOUS)

    def send_images(self, references: Collection[str], images: ImageStore) -> None:
        """Copy to the folder the images that it does not have; those that this device does not have are skipped."""
        if not references:
            return
        present = set(self._folder.list_files())
        for reference in sorted(references):
            name = _image_name(reference)
            data = None if name in present else images.read(reference)
            if data is not None:
                write_safely(self._folder, name, data)

    def fetch_images(self, references: Collection[str], images: ImageStore) -> list[str]:
        """Copy to this device the images that it does not have.

        Returns:
            The references whose image is not in the folder or is damaged.
        """
        wanted = sorted(reference for reference in references if not images.contains(reference))
        if not wanted:
            return []
        present = set(self._folder.list_files())
        return [reference for reference in wanted if not self._fetch(reference, present, images)]

    def clean(self, references: Collection[str], state: SyncState, now: float) -> int:
        """Delete the images and the incomplete files that nobody has used for one day.

        Args:
            references: The images in use.
            state: Remembers since when each file is unused.
            now: Seconds since the epoch on this device.

        Returns:
            How many files were deleted.

        Raises:
            OSError: If the state cannot be written.
        """
        used = {_image_name(reference) for reference in references}
        names = [name for name in self._folder.list_files() if name.startswith(PREFIX)]
        unused = [
            name for name in names if name.endswith(PARTIAL_SUFFIX) or (_IMAGE.fullmatch(name) and name not in used)
        ]
        abandoned = state.abandoned(unused, now)
        for name in abandoned:
            self._folder.delete(name)
        return len(abandoned)

    def _fetch(self, reference: str, present: Collection[str], images: ImageStore) -> bool:
        """Copy an image to this device; return False when it is missing or its content does not match its name."""
        name = _image_name(reference)
        if name not in present:
            return False
        try:
            return images.add_checked(self._folder.read(name), reference)
        except AddonError as error:
            if error.code not in (ErrorCode.REMOTE_FILE_MISSING, ErrorCode.IMAGE_UNREADABLE):
                raise
            return False


def _image_name(reference: str) -> str:
    """Return the name in the folder of the image of a reference."""
    return f"{PREFIX}-{reference[len(image_store.PREFIX) :]}"
