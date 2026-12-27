"""Tests of the synchronization on request and of the automatic one."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager import main
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import sync
from resources.lib.favmanager.features.sync import INTERVAL_SECONDS, LOCK_FILE, QUIET_SECONDS, AutomaticSync
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.kodi.vfs_folder import VfsFolder
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings
from resources.lib.favmanager.remote.shared_folder import DOCUMENT
from resources.lib.favmanager.remote.synchronizer import LocalFiles, Synchronizer
from resources.lib.favmanager.storage.file_lock import exclusive_lock
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.library_store import LibraryStore

OWN_PAGE = "String.StartsWith(Container.FolderPath,plugin://plugin.program.favourites.manager)"
GONE = "Another device deleted 12 items: a safety copy was saved here"


class OtherDevice:
    """Another device that uses the same destination."""

    def __init__(self, profile: Path, share: FakeVfs) -> None:
        profile.mkdir()
        self.store = LibraryStore(profile, lambda text: None)
        self._files = LocalFiles(profile, self.store, ImageStore(profile / "images"))
        self._remote = VfsFolder(share.url)

    def sync(self) -> None:
        """Synchronize once."""
        Synchronizer(self._files, self._remote, lambda *values: None).run()


@pytest.fixture
def share(kodi: FakeKodi, vfs: FakeVfs) -> FakeVfs:
    """Turn on the synchronization through the share, with twelve favourites on this device."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    kodi.sync_enabled = True
    with library_store().edit() as library:
        for number in range(12):
            library.add_favourite(ROOT_ID, f"n{number:02}", "cmd")
    return vfs


@pytest.fixture
def other(tmp_path: Path, share: FakeVfs) -> OtherDevice:
    """Return the other device, equal to this one after a synchronization of both."""
    AutomaticSync(0).step(0, False)
    device = OtherDevice(tmp_path / "other", share)
    device.sync()
    return device


def add(store: LibraryStore, name: str) -> None:
    """Add a favourite."""
    with store.edit() as library:
        library.add_favourite(ROOT_ID, name, "cmd")


def delete_all(store: LibraryStore) -> None:
    """Move every item to the trash."""
    with store.edit() as library:
        for item in library.children(ROOT_ID):
            library.delete(item.id)


def names() -> list[str]:
    """Return the names of the favourites of this device."""
    return [item.name for item in library_store().load().descendants(ROOT_ID)]


def test_sync_now(kodi: FakeKodi, share: FakeVfs, other: OtherDevice) -> None:
    """It works also when the automatic synchronization is off, and the page on the screen shows the news."""
    kodi.sync_enabled = False
    kodi.true_conditions.add(OWN_PAGE)
    add(other.store, "new")
    other.sync()

    main.run(["plugin://plugin.program.favourites.manager/sync", "-1", ""])

    assert names()[-1] == "new"
    assert kodi.working == ["Synchronization in progress"]
    assert kodi.notifications == ["The favourites are synchronized"]
    assert "Container.Refresh" in kodi.builtins


def test_sync_now_tells_the_many_deletions(kodi: FakeKodi, other: OtherDevice) -> None:
    """Another page of Kodi is not reloaded."""
    delete_all(other.store)
    other.sync()

    sync.sync_now(Request("/sync", -1))

    assert names() == []
    assert kodi.notifications == [GONE]
    assert kodi.builtins == []


@pytest.mark.parametrize("busy", [True, False])
def test_sync_now_that_cannot_run(kodi: FakeKodi, share: FakeVfs, monkeypatch: pytest.MonkeyPatch, busy: bool) -> None:
    """Another synchronization does not end, or the lock file cannot be opened."""
    monkeypatch.setattr(sync, "LOCK_WAIT_SECONDS", 0.1)
    if not busy:
        (addon.profile_dir() / LOCK_FILE).mkdir()
        with pytest.raises(AddonError) as caught:
            sync.sync_now(Request("/sync", -1))
    else:
        with exclusive_lock(addon.profile_dir() / LOCK_FILE, 0), pytest.raises(AddonError) as caught:
            sync.sync_now(Request("/sync", -1))

    assert caught.value.code is (ErrorCode.SYNC_BUSY if busy else ErrorCode.BACKUP_NOT_SAVED)


@pytest.mark.parametrize("configured", [True, False])
def test_automatic_sync_is_silent_until_it_is_ready(kodi: FakeKodi, share: FakeVfs, configured: bool) -> None:
    """It is off, or it has no destination yet; it starts as soon as the settings change."""
    ready = kodi.remote
    kodi.sync_enabled = not configured
    kodi.remote = ready if configured else RemoteSettings(RemoteKind.FOLDER, "", FtpServer(""))
    automatic = AutomaticSync(0)
    automatic.step(0, False)
    assert not (share.root / DOCUMENT).exists()

    kodi.sync_enabled, kodi.remote = True, ready
    automatic.step(5, False)
    assert not (share.root / DOCUMENT).exists()
    automatic.step(10, True)

    assert (share.root / DOCUMENT).exists()
    assert (kodi.notifications, kodi.working) == ([], [])


def test_automatic_sync_follows_the_changes(kodi: FakeKodi, other: OtherDevice) -> None:
    """Those of this device after a pause, those of the others at the next round."""
    automatic = AutomaticSync(0)
    automatic.step(0, False)
    add(other.store, "far")
    other.sync()
    add(library_store(), "near")
    automatic.step(100, False)
    automatic.step(100 + QUIET_SECONDS - 1, False)
    assert "far" not in names()
    automatic.step(100 + QUIET_SECONDS, False)
    assert {"near", "far"} <= set(names())

    # The synchronization itself changed the library: it runs once more, and then it waits for the next round.
    automatic.step(200, False)
    automatic.step(300, False)
    add(other.store, "later")
    other.sync()
    automatic.step(300 + INTERVAL_SECONDS - 1, False)
    assert "later" not in names()
    automatic.step(300 + INTERVAL_SECONDS, False)
    assert "later" in names()


def test_automatic_sync_tells_the_many_deletions_after_the_playback(kodi: FakeKodi, other: OtherDevice) -> None:
    """The deletions themselves do not wait."""
    delete_all(other.store)
    other.sync()
    kodi.true_conditions.add("Player.HasMedia")
    automatic = AutomaticSync(0)
    automatic.step(0, False)
    assert (names(), kodi.notifications) == ([], [])

    kodi.true_conditions.clear()
    automatic.step(5, False)
    automatic.step(10, False)

    assert kodi.notifications == [GONE]


def test_automatic_sync_tells_a_failure_once(kodi: FakeKodi, share: FakeVfs) -> None:
    """Until it succeeds or the user changes the settings; every failure is in the log."""
    share.online = False
    automatic = AutomaticSync(0)
    for moment in range(3):
        automatic.step(moment * INTERVAL_SECONDS, False)
    assert len(kodi.notifications) == 1
    assert len([line for line in kodi.log if line.startswith("Automatic synchronization")]) == 3

    automatic.step(3 * INTERVAL_SECONDS, True)
    assert len(kodi.notifications) == 2
    share.online = True
    automatic.step(4 * INTERVAL_SECONDS, False)
    share.online = False
    automatic.step(5 * INTERVAL_SECONDS, False)
    assert len(kodi.notifications) == 3


def test_automatic_sync_forgets_a_failure_followed_by_a_success(kodi: FakeKodi, share: FakeVfs) -> None:
    """A failure that waited for the end of the playback is not told once a synchronization succeeded."""
    kodi.true_conditions.add("Player.HasMedia")
    share.online = False
    automatic = AutomaticSync(0)
    automatic.step(0, False)
    share.online = True
    automatic.step(INTERVAL_SECONDS, False)

    kodi.true_conditions.clear()
    automatic.step(INTERVAL_SECONDS + 5, False)

    assert kodi.notifications == []


def test_automatic_sync_does_not_disturb_the_one_of_the_user(kodi: FakeKodi, share: FakeVfs) -> None:
    """It neither waits nor tells anything."""
    with exclusive_lock(addon.profile_dir() / LOCK_FILE, 0):
        AutomaticSync(0).step(0, False)

    assert kodi.notifications == []
    assert not (share.root / DOCUMENT).exists()


def test_service_synchronizes_until_kodi_closes(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """The settings changed during a wait are noticed at the next step."""
    steps: list[bool] = []
    waited: list[float] = []

    def wait(monitor: main.SettingsMonitor, timeout: float) -> bool:
        waited.append(timeout)
        if len(waited) == 3:
            monitor.onSettingsChanged()
        return len(waited) == 5

    monkeypatch.setattr("xbmc.Monitor.waitForAbort", wait)
    monkeypatch.setattr(AutomaticSync, "step", lambda self, now, settings_changed: steps.append(settings_changed))
    main.run_service()

    assert steps == [False, False, True, False]
    assert waited == [30, 5, 5, 5, 5]
