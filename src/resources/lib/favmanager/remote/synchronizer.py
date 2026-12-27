"""Synchronization of the library of this device with the shared document.

Order of the writings: images, shared document, library, base. An interruption at any point leaves complete files, and
the next synchronization goes on from there without losing or repeating a change.

No kind of destination has reliable locks. The document is read again just before replacing it and just after: if
another device wrote in the meantime, everything starts again from its version. Two devices can still write in the same
instant, and one version is lost: the device that wrote it finds that the history of the document does not contain it,
and merges its changes again, starting from the last version that the two devices had in common.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import Item
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.merge import Discarded, Losses, count_losses, merge
from resources.lib.favmanager.remote.remote_folder import RemoteFolder
from resources.lib.favmanager.remote.shared_folder import SharedFolder
from resources.lib.favmanager.storage.image_store import ImageStore, image_references
from resources.lib.favmanager.storage.library_store import LibraryStore
from resources.lib.favmanager.storage.safety_copies import SafetyCopies
from resources.lib.favmanager.storage.shared_document import SharedDocument, next_version
from resources.lib.favmanager.storage.sync_state import SyncState

ATTEMPTS = 5
# Commands and paths can contain credentials: their values never go into the log.
_PRIVATE_FIELDS = frozenset({"command", "icon", "fanart"})


@dataclass(frozen=True)
class Outcome:
    """What a synchronization did to the library of this device.

    ``losses`` tells how many items left its folders: when they are many, a safety copy was saved.
    """

    changed: bool
    losses: Losses


@dataclass(frozen=True)
class LocalFiles:
    """The files of this device: the data folder of the addon, its library and its images."""

    profile: Path
    store: LibraryStore
    images: ImageStore


class Synchronizer:
    """Keeps the library of this device equal to the shared one.

    Args:
        local: The files of this device.
        remote: The open destination folder.
        log: Receives a text with ``%s`` placeholders and its values.
        now: Source of the local time.
    """

    def __init__(
        self,
        local: LocalFiles,
        remote: RemoteFolder,
        log: Callable[..., None],
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._local = local
        self._shared = SharedFolder(remote)
        self._state = SyncState(local.profile)
        self._copies = SafetyCopies(local.profile)
        self._log = log
        self._now = now

    def run(self) -> Outcome:
        """Synchronize the library.

        Returns:
            What changed on this device.

        Raises:
            AddonError: If the destination cannot be used or its document is damaged or too new, ``SYNC_BUSY`` if other
                devices keep writing. The library of this device is then unchanged.
        """
        for _ in range(ATTEMPTS):
            shared = self._shared.read_document()
            before = self._local.store.load().items()
            merged = merge(self._base_items(shared), before, shared.items if shared else [])
            document = shared if shared and merged.items == shared.items else self._send(shared, merged.items)
            if document is None:
                self._log("Another device is synchronizing: starting again")
                continue
            self._log_discarded(merged.discarded)
            references = image_references(document.items)
            missing = self._shared.fetch_images(references, self._local.images)
            if missing:
                self._log("Images not found in the destination: %s", len(missing))
            try:
                outcome = self._apply(before, document.items)
                self._state.save_base(document)
                self._clean(references)
            except OSError as error:
                raise AddonError(ErrorCode.BACKUP_NOT_SAVED, str(error)) from error
            return outcome
        raise AddonError(ErrorCode.SYNC_BUSY, f"{ATTEMPTS} attempts")

    def _base_items(self, shared: SharedDocument | None) -> list[Item] | None:
        """Return the last content common to this device and to the shared document.

        It is not known at the first synchronization, when the destination was changed or emptied, and when the library
        file of this device was lost: then the merge does not remove anything.
        """
        base = self._state.base_of(shared) if shared and self._local.store.is_intact() else None
        return base.items if base else None

    def _send(self, shared: SharedDocument | None, items: list[Item]) -> SharedDocument | None:
        """Write a new version of the shared document.

        Args:
            shared: The version that the new one comes from, None when there is none.
            items: The new content.

        Returns:
            The new version, None if another device wrote in the meantime.
        """
        self._shared.send_images(image_references(items), self._local.images)
        if _version(self._shared.read_document()) != _version(shared):
            return None
        document = next_version(shared, items)
        try:
            self._shared.write_document(document)
        except AddonError as error:
            # Two devices that rename the same files together get in each other's way.
            if error.code is not ErrorCode.REMOTE_REFUSED or _version(self._shared.read_document()) == _version(shared):
                raise
            return None
        return document if _version(self._shared.read_document()) == document.id else None

    def _apply(self, before: Iterable[Item], items: Iterable[Item]) -> Outcome:
        """Change the library of this device, keeping what the user changed during the synchronization.

        Args:
            before: The content that was merged.
            items: The result of the merge.

        Raises:
            OSError: If the safety copy cannot be written; the library is then unchanged.
        """
        with self._local.store.edit() as library:
            result = Library(merge(before, library.items(), items).items)
            losses = count_losses(library, result)
            if losses.are_many:
                self._copies.save(library, self._local.images, self._now())
                self._log("Many items deleted by another device: %s of %s", losses.count, losses.total)
            changed = result.items() != library.items()
            if changed:
                library.adopt(result.items())
        return Outcome(changed, losses)

    def _clean(self, references: set[str]) -> None:
        """Once a day delete what nobody uses in the destination and send again the images that it lost.

        The synchronization is already complete: a failure of the destination is only logged.

        Raises:
            OSError: If the state of this device cannot be written.
        """
        now = self._now().timestamp()
        if not self._state.cleaning_is_due(now):
            return
        try:
            self._shared.send_images(references, self._local.images)
            deleted = self._shared.clean(references, self._state, now)
        except AddonError as error:
            self._log("The destination was not cleaned: %s", error)
            return
        self._log("Unused files deleted from the destination: %s", deleted)

    def _log_discarded(self, discarded: Iterable[Discarded]) -> None:
        """Write to the log the values that lost against the change of another device."""
        for entry in discarded:
            value = "(private)" if entry.field in _PRIVATE_FIELDS else entry.value
            self._log("Conflict on %s of %s: discarded %s", entry.field, entry.item_id, value)


def _version(document: SharedDocument | None) -> str:
    """Return the id of a version, empty when there is no document."""
    return document.id if document else ""
