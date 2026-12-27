"""Tests of the files that the devices share."""

from __future__ import annotations

from pathlib import Path

import pytest

from memory_folder import MemoryFolder
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.remote.remote_folder import write_safely
from resources.lib.favmanager.remote.shared_folder import DOCUMENT, PREFIX, PREVIOUS, SharedFolder
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.shared_document import next_version
from resources.lib.favmanager.storage.sync_state import DAY_SECONDS, SyncState


@pytest.fixture
def folder() -> MemoryFolder:
    """Return an empty folder."""
    return MemoryFolder()


@pytest.fixture
def shared(folder: MemoryFolder) -> SharedFolder:
    """Return the shared files of the folder."""
    return SharedFolder(folder)


def test_no_document(shared: SharedFolder) -> None:
    """A folder never used for the synchronization."""
    assert shared.read_document() is None


def test_the_previous_document_stays(folder: MemoryFolder, shared: SharedFolder) -> None:
    """No file is ever replaced by a rename and no temporary file remains."""
    documents = [next_version(None, [])]
    for _ in range(3):
        documents.append(next_version(documents[-1], []))
    for document in documents:
        shared.write_document(document)
        assert shared.read_document() == document
    assert sorted(folder.files) == sorted([DOCUMENT, PREVIOUS])
    del folder.files[DOCUMENT]

    assert shared.read_document() == documents[-2]


@pytest.mark.parametrize("operation", ["write", "delete", "rename"])
def test_an_interrupted_writing_leaves_a_document(folder: MemoryFolder, shared: SharedFolder, operation: str) -> None:
    """At any step there is a complete document to read."""
    first, second, third = (next_version(None, []) for _ in range(3))
    shared.write_document(first)
    shared.write_document(second)

    def interrupt(current: str, name: str) -> None:
        if current == operation:
            raise AddonError(ErrorCode.REMOTE_UNREACHABLE, name)

    folder.before = interrupt
    with pytest.raises(AddonError):
        shared.write_document(third)
    folder.before = lambda operation, name: None

    assert shared.read_document() == second


def test_an_interruption_between_the_two_renames(folder: MemoryFolder, shared: SharedFolder) -> None:
    """Only the previous document is there, and it is used."""
    first, second = (next_version(None, []) for _ in range(2))
    shared.write_document(first)

    def interrupt(operation: str, name: str) -> None:
        if operation == "rename" and name != DOCUMENT:
            raise AddonError(ErrorCode.REMOTE_UNREACHABLE, name)

    folder.before = interrupt
    with pytest.raises(AddonError):
        shared.write_document(second)

    assert DOCUMENT not in folder.files
    assert shared.read_document() == first


def test_a_damaged_document_is_not_replaced_by_the_previous_one(folder: MemoryFolder, shared: SharedFolder) -> None:
    """Something is wrong on the server: the user has to know it."""
    shared.write_document(next_version(None, []))
    shared.write_document(next_version(None, []))
    folder.files[DOCUMENT] = b""

    with pytest.raises(AddonError) as caught:
        shared.read_document()
    assert caught.value.code is ErrorCode.SYNC_DAMAGED


def test_a_failed_writing_removes_its_temporary_file(folder: MemoryFolder) -> None:
    """When the server still answers."""
    folder.files["a"] = b"old"
    with pytest.raises(AddonError):
        write_safely(folder, "a", b"new")

    assert folder.files == {"a": b"old"}


def test_images_travel_through_the_folder(folder: MemoryFolder, shared: SharedFolder, tmp_path: Path) -> None:
    """Only the missing ones are copied; the ones that nobody has are reported."""
    here, there = ImageStore(tmp_path / "here"), ImageStore(tmp_path / "there")
    first, second = here.add(b"1", "png"), here.add(b"2", "jpg")
    lost = f"image:{'0' * 64}.png"
    references = {first, second, lost}
    shared.send_images(references, here)
    folder.operations.clear()
    shared.send_images(references, here)
    assert "write" not in folder.operations

    assert shared.fetch_images(references, there) == [lost]
    assert [there.read(reference) for reference in (first, second)] == [b"1", b"2"]
    folder.operations.clear()
    assert shared.fetch_images({first, second}, there) == []
    assert folder.operations == []


def test_a_damaged_image_is_not_saved(folder: MemoryFolder, shared: SharedFolder, tmp_path: Path) -> None:
    """The name is the digest of the content."""
    images = ImageStore(tmp_path)
    reference = images.add(b"1", "png")
    shared.send_images({reference}, images)
    (name,) = folder.files
    for damaged in (b"other", b""):
        folder.files[name] = damaged
        other = ImageStore(tmp_path / "other")
        assert shared.fetch_images({reference}, other) == [reference]
        assert not other.contains(reference)


def test_clean_deletes_only_what_nobody_uses(folder: MemoryFolder, shared: SharedFolder, tmp_path: Path) -> None:
    """After one day, and never the documents, the backups or the files of others."""
    images, state = ImageStore(tmp_path / "images"), SyncState(tmp_path)
    used, unused = images.add(b"1", "png"), images.add(b"2", "png")
    shared.send_images({used, unused}, images)
    shared.write_document(next_version(None, []))
    folder.files[f"{DOCUMENT}.0123abcd.part"] = b""
    folder.files["favourites-manager_a_0123abcd_20261227-100000.zip.part"] = b""
    folder.files["holiday.png"] = b""

    assert shared.clean({used}, state, 0) == 0
    assert shared.clean({used}, state, DAY_SECONDS) == 2
    assert sorted(folder.files) == sorted(
        [DOCUMENT, f"{PREFIX}-{used[6:]}", "favourites-manager_a_0123abcd_20261227-100000.zip.part", "holiday.png"]
    )
