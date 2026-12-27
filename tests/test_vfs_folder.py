"""Tests of the folder read through Kodi, with a fake share."""

from __future__ import annotations

import pytest

from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi.vfs_folder import VfsFolder
from resources.lib.favmanager.remote.remote_folder import write_safely


def assert_error(code: ErrorCode, action) -> None:
    """Check that an action fails with a code and never tells the credentials."""
    with pytest.raises(AddonError) as caught:
        action()
    assert caught.value.code is code
    assert "secret" not in str(caught.value)


def test_every_operation(vfs: FakeVfs) -> None:
    """Files are written, listed without the folders, read, replaced and deleted."""
    (vfs.root / "folder").mkdir()
    folder = VfsFolder(vfs.url.rstrip("/"))

    write_safely(folder, "a.zip", b"old")
    write_safely(folder, "a.zip", b"new")
    assert folder.list_files() == ["a.zip"]
    assert folder.read("a.zip") == b"new"
    folder.delete("a.zip")
    assert folder.list_files() == []
    folder.close()


def test_missing_file(vfs: FakeVfs) -> None:
    """A missing file of an available folder has its own error."""
    folder = VfsFolder(vfs.url)

    assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.read("x"))
    assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.delete("x"))
    assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.rename("x", "y"))


def test_lost_share_is_never_empty_nor_without_the_file(vfs: FakeVfs) -> None:
    """Kodi answers "nothing" when the share is not available."""
    folder = VfsFolder(vfs.url)
    folder.write("a", b"1")
    vfs.online = False

    for action in (
        folder.list_files,
        lambda: folder.read("a"),
        lambda: folder.write("b", b"1"),
        lambda: folder.delete("a"),
        lambda: folder.rename("a", "b"),
        lambda: VfsFolder(vfs.url),
    ):
        assert_error(ErrorCode.REMOTE_UNREACHABLE, action)


def test_read_only_share(vfs: FakeVfs) -> None:
    """Every change is refused."""
    folder = VfsFolder(vfs.url)
    folder.write("a", b"1")
    vfs.writable = False

    assert_error(ErrorCode.REMOTE_REFUSED, lambda: folder.write("b", b"1"))
    assert_error(ErrorCode.REMOTE_REFUSED, lambda: folder.delete("a"))
    assert_error(ErrorCode.REMOTE_REFUSED, lambda: folder.rename("a", "b"))


def test_incomplete_transfers_are_errors(vfs: FakeVfs) -> None:
    """The size is checked after a write and after a read."""
    folder = VfsFolder(vfs.url)
    folder.write("a", b"12345")
    vfs.lost_bytes = 2

    assert_error(ErrorCode.REMOTE_UNREACHABLE, lambda: folder.read("a"))
    assert_error(ErrorCode.REMOTE_REFUSED, lambda: write_safely(folder, "a", b"67890"))
    vfs.lost_bytes = 0
    assert folder.read("a") == b"12345"
