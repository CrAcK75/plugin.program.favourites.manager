"""Tests of the backup on request and of the daily one."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager import main
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import backup
from resources.lib.favmanager.features.backup import LOCK_FILE, backup_now, daily_backup, start_daily_backup
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings
from resources.lib.favmanager.storage.file_lock import exclusive_lock

BASE = "plugin://plugin.program.favourites.manager"
START_DAILY = f"RunPlugin({BASE}/backup/daily)"


class Clock:
    """Replaces ``datetime`` in the module: its time moves only when the test asks."""

    moment = datetime(2026, 12, 27, 10, 0, 0)

    @classmethod
    def now(cls) -> datetime:
        return cls.moment


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> type[Clock]:
    """Start every test at the same time."""
    monkeypatch.setattr(Clock, "moment", Clock.moment)
    monkeypatch.setattr(backup, "datetime", Clock)
    return Clock


@pytest.fixture
def share(kodi: FakeKodi, vfs: FakeVfs) -> FakeVfs:
    """Choose the share as destination, with one favourite to save."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    with library_store().edit() as library:
        library.add_favourite(ROOT_ID, "a", "cmd")
    return vfs


def files(share: FakeVfs) -> list[str]:
    """Return the names of the files of the share."""
    return sorted(path.name for path in share.root.iterdir())


def test_backup_now_always_makes_a_new_one(kodi: FakeKodi, share: FakeVfs, clock: type[Clock]) -> None:
    """The backup of today does not stop a request of the user, and the newest five are kept."""
    for _ in range(7):
        clock.moment += timedelta(minutes=1)
        backup_now(Request("/backup"))

    assert len(files(share)) == 5
    assert files(share)[0].startswith("favourites-manager_Living-room_")
    assert files(share)[0].endswith("_20261227-100300.zip")
    assert kodi.notifications == ["Backup completed"] * 7


def test_backup_now_without_destination(kodi: FakeKodi) -> None:
    """The user has to choose one."""
    with pytest.raises(AddonError) as caught:
        backup_now(Request("/backup"))

    assert caught.value.code is ErrorCode.REMOTE_NOT_CONFIGURED


def test_daily_backup_is_made_once(kodi: FakeKodi, share: FakeVfs, clock: type[Clock]) -> None:
    """Nothing the same day, a new one the day after, always silent."""
    daily_backup(Request("/backup/daily"))
    clock.moment += timedelta(hours=5)
    daily_backup(Request("/backup/daily"))
    assert len(files(share)) == 1
    clock.moment += timedelta(days=1)
    daily_backup(Request("/backup/daily"))

    assert len(files(share)) == 2
    assert kodi.notifications == kodi.working == []


def test_daily_backup_after_a_manual_one_does_nothing(kodi: FakeKodi, share: FakeVfs, clock: type[Clock]) -> None:
    """Also when only the destination remembers the backup of today."""
    backup_now(Request("/backup"))
    state = addon.profile_dir() / "backup-state.json"
    state.write_text(state.read_text().replace("2026-12-27", "2026-12-20"))
    clock.moment += timedelta(hours=1)
    daily_backup(Request("/backup/daily"))

    assert len(files(share)) == 1
    start_daily_backup()
    assert kodi.builtins == []


def test_daily_backup_skips_an_empty_library(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """After a new installation the good backups are not replaced by empty ones."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    daily_backup(Request("/backup/daily"))

    assert files(vfs) == []


def test_daily_backup_shows_only_the_first_failure(kodi: FakeKodi, share: FakeVfs, clock: type[Clock]) -> None:
    """It is tried again after half an hour, and the credentials are never in the log."""
    share.online = False
    daily_backup(Request("/backup/daily"))
    clock.moment += timedelta(minutes=10)
    share.online = True
    daily_backup(Request("/backup/daily"))
    assert files(share) == []
    share.online = False
    clock.moment += timedelta(minutes=30)
    daily_backup(Request("/backup/daily"))
    assert kodi.notifications == ["The folder or the server cannot be reached"]
    share.online = True
    clock.moment += timedelta(minutes=30)
    daily_backup(Request("/backup/daily"))

    assert len(files(share)) == 1
    assert not any("secret" in line for line in kodi.log)


def test_backup_deletes_the_remains_of_an_interrupted_one(kodi: FakeKodi, share: FakeVfs, clock: type[Clock]) -> None:
    """The incomplete file stays only for one day."""
    backup_now(Request("/backup"))
    (name,) = files(share)
    (share.root / name).rename(share.root / f"{name}.0123abcd.part")
    clock.moment += timedelta(days=2)
    backup_now(Request("/backup"))

    assert len(files(share)) == 1
    assert files(share)[0].endswith(".zip")


def test_daily_backup_already_running(kodi: FakeKodi, share: FakeVfs) -> None:
    """Two scripts never make the same backup."""
    with exclusive_lock(addon.profile_dir() / LOCK_FILE, timeout=0):
        daily_backup(Request("/backup/daily"))

    assert files(share) == []


def test_failed_cleaning_does_not_fail_the_backup(
    kodi: FakeKodi, share: FakeVfs, clock: type[Clock], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The backup is already there."""
    monkeypatch.setattr(backup, "KEPT_BACKUPS", 0)
    monkeypatch.setattr("xbmcvfs.delete", lambda url: False)
    backup_now(Request("/backup"))

    assert kodi.notifications == ["Backup completed"]
    assert any("Old backups not deleted" in line for line in kodi.log)


def test_using_the_addon_starts_the_daily_backup(kodi: FakeKodi, share: FakeVfs) -> None:
    """Pages start it when it is due; its own routes do not."""
    main.run([BASE + "/", "1", ""])
    assert kodi.builtins == [START_DAILY]
    main.run([BASE + "/backup/daily", "-1", ""])
    main.run([BASE + "/", "1", ""])

    assert kodi.builtins == [START_DAILY]


def test_without_destination_nothing_starts(kodi: FakeKodi) -> None:
    """The daily backup needs a destination."""
    main.run([BASE + "/", "1", ""])

    assert kodi.builtins == []


@pytest.mark.parametrize(("waits", "expected"), [([False, True], [START_DAILY]), ([True], [])])
def test_service_starts_the_daily_backup(
    kodi: FakeKodi, share: FakeVfs, monkeypatch: pytest.MonkeyPatch, waits: list[bool], expected: list[str]
) -> None:
    """Unless Kodi closes in the meantime."""
    cleaned: list[bool] = []
    monkeypatch.setattr("xbmc.Monitor.waitForAbort", lambda self, timeout: waits.pop(0))
    for name in ("purge_expired", "delete_unused_images"):
        monkeypatch.setattr(main.trash, name, lambda: cleaned.append(True))
    main.run_service()

    assert kodi.builtins == expected
    assert cleaned == [True, True] * len(expected)
    assert not waits
