"""Tests of the restore."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features.backup import backup_now
from resources.lib.favmanager.features.restore import restore_backup
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings
from resources.lib.favmanager.storage.library_store import BACKUP_FILE, DAMAGED_FILE, LIBRARY_FILE

REPLACE_ALL, ADD_MISSING, CANCEL = 0, 1, -1


@pytest.fixture
def share(kodi: FakeKodi, vfs: FakeVfs) -> FakeVfs:
    """Make a backup of folder "f" with favourite "a", then delete "a", rename "f" and add "b"."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "f")
        library.update(folder.id, icon=image_store().add(b"picture", "png"))
        first = library.add_favourite(folder.id, "a", "cmd")
    backup_now(Request("/backup"))
    for image in (addon.profile_dir() / "images").iterdir():
        image.unlink()
    with library_store().edit() as library:
        library.delete(first.id)
        library.update(folder.id, name="renamed")
        library.add_favourite(ROOT_ID, "b", "cmd")
    kodi.notifications.clear()
    return vfs


def names() -> list[str]:
    """Return the names of the library."""
    return [item.name for item in library_store().load().descendants(ROOT_ID)]


def restore(kodi: FakeKodi, *choices: int) -> None:
    """Run the view with the answers of the user."""
    kodi.choices.extend(choices)
    restore_backup(Request("/restore"))


def test_replace_everything(kodi: FakeKodi, share: FakeVfs) -> None:
    """The library and its images are the ones of the backup."""
    restore(kodi, 0, REPLACE_ALL)

    assert names() == ["f", "a"]
    assert len(list((addon.profile_dir() / "images").iterdir())) == 1
    assert kodi.notifications == ["Backup restored"]
    assert kodi.builtins == ["Container.Refresh"]
    assert kodi.shown_choices[0][0].endswith(" - Living-room")


def test_add_only_what_is_missing(kodi: FakeKodi, share: FakeVfs) -> None:
    """The later changes stay."""
    restore(kodi, 0, ADD_MISSING)

    assert names() == ["renamed", "a", "b"]
    assert kodi.notifications == ["Items added: 1"]


def test_safety_copy_restores_the_previous_state(kodi: FakeKodi, share: FakeVfs) -> None:
    """It is available even when the destination is not."""
    restore(kodi, 0, REPLACE_ALL)
    share.online = False
    restore(kodi, 0, REPLACE_ALL)

    assert names() == ["renamed", "b"]
    assert kodi.shown_choices[2][0].startswith("Safety copy: ")
    assert kodi.notifications[1] == "The folder or the server cannot be reached"


@pytest.mark.parametrize("choices", [(CANCEL,), (0, CANCEL)])
def test_cancel_changes_nothing(kodi: FakeKodi, share: FakeVfs, choices: tuple[int, ...]) -> None:
    """Both questions can stop the restore, before the safety copy."""
    restore(kodi, *choices)

    assert names() == ["renamed", "b"]
    assert not (addon.profile_dir() / "safety").exists()


def test_invalid_backup_changes_nothing(kodi: FakeKodi, share: FakeVfs) -> None:
    """The zip is checked before the second question."""
    (path,) = share.root.iterdir()
    path.write_bytes(path.read_bytes()[:-30])

    with pytest.raises(AddonError) as caught:
        restore(kodi, 0)

    assert caught.value.code is ErrorCode.BACKUP_INVALID
    assert names() == ["renamed", "b"]


def test_damaged_library_is_replaced(kodi: FakeKodi, share: FakeVfs) -> None:
    """The restore is the way out when no local file can be read."""
    for name in (LIBRARY_FILE, BACKUP_FILE):
        (addon.profile_dir() / name).write_bytes(b"damaged")
    restore(kodi, 0, REPLACE_ALL)

    assert names() == ["f", "a"]
    assert (addon.profile_dir() / DAMAGED_FILE).read_bytes() == b"damaged"


def test_safety_copies_without_a_destination(kodi: FakeKodi, share: FakeVfs) -> None:
    """They are on this device: nothing is wrong."""
    restore(kodi, 0, REPLACE_ALL)
    kodi.notifications.clear()
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, "", FtpServer(""))
    restore(kodi, 0, REPLACE_ALL)

    assert kodi.notifications == ["Backup restored"]


def test_no_backups(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """Nothing to choose from."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    restore(kodi)

    assert kodi.notifications == ["No backups found"]
