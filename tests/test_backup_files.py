"""Tests of the names of the backups, of the state of the daily one and of the safety copies."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.backup_archive import BackupArchive
from resources.lib.favmanager.storage.backup_name import (
    abandoned_partials,
    backup_name,
    exists_for_day,
    outdated,
    parse_backups,
)
from resources.lib.favmanager.storage.backup_state import STATE_FILE, BackupState
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.safety_copies import KEPT_COPIES, SafetyCopies

NOW = datetime(2026, 12, 27, 15, 30, 5)
MINE = "0123abcd"
OTHER = "ffffffff"


@pytest.mark.parametrize(
    ("device", "expected"),
    [("Kodi (salotto)", "Kodi-salotto"), ("Caffè_1/../x", "Caffe-1-x"), ("", "kodi"), ("電視", "kodi")],
)
def test_backup_name_is_safe_and_read_back(device: str, expected: str) -> None:
    """Only letters, digits and hyphens of the device are kept."""
    name = backup_name(device, MINE, NOW)

    assert name == f"favourites-manager_{expected}_{MINE}_20261227-153005.zip"
    (backup,) = parse_backups([name])
    assert (backup.device_name, backup.device_id, backup.moment) == (expected, MINE, NOW)


def test_long_device_name_is_cut() -> None:
    """The result is still recognized."""
    assert len(parse_backups([backup_name("x" * 200, MINE, NOW)])) == 1


def test_parse_backups_ignores_other_files_and_sorts() -> None:
    """Partial files and impossible dates are not backups."""
    old, new = backup_name("a", MINE, NOW), backup_name("a", OTHER, NOW + timedelta(seconds=1))
    wrong = [f"{old}.part", "library.json", f"favourites-manager_a_{MINE}_20269999-999999.zip"]

    assert [backup.name for backup in parse_backups([old, *wrong, new])] == [new, old]


def test_outdated_counts_only_the_device() -> None:
    """The backups of the other devices are never deleted."""
    mine = [backup_name("a", MINE, NOW - timedelta(days=day)) for day in range(7)]
    other = [backup_name("a", OTHER, NOW - timedelta(days=100 + day)) for day in range(7)]

    assert [backup.name for backup in outdated(parse_backups(mine + other), MINE, 5)] == mine[5:]


def test_abandoned_partials_are_old_and_of_the_device() -> None:
    """A backup in progress and the files of the others stay."""
    old, new = (backup_name("a", MINE, NOW - timedelta(days=days)) for days in (2, 0))
    other = backup_name("a", OTHER, NOW - timedelta(days=2))
    names = [old, f"{old}.part", f"{old}.0123abcd.part", f"{new}.0123abcd.part", f"{other}.part", "x.zip.part"]

    assert abandoned_partials(names, MINE, NOW) == names[1:3]


def test_exists_for_day_checks_device_and_day() -> None:
    """A backup of another device or of yesterday does not count."""
    backups = parse_backups([backup_name("a", OTHER, NOW), backup_name("a", MINE, NOW - timedelta(days=1))])

    assert not exists_for_day(backups, MINE, NOW.date())
    assert exists_for_day(backups, OTHER, NOW.date())
    assert exists_for_day(backups, MINE, date(2026, 12, 26))


def test_device_id_does_not_change(tmp_path: Path) -> None:
    """It is created once."""
    created = BackupState(tmp_path).device_id()

    assert BackupState(tmp_path).device_id() == created
    assert len(created) == 8


def test_daily_backup_is_due_once_a_day(tmp_path: Path) -> None:
    """Done today, no more until tomorrow."""
    state = BackupState(tmp_path)
    assert state.is_due(NOW)
    state.record_done(NOW)

    assert not BackupState(tmp_path).is_due(NOW)
    assert BackupState(tmp_path).is_due(NOW + timedelta(days=1))


def test_failed_attempt_is_repeated_after_half_an_hour(tmp_path: Path) -> None:
    """A clock moved back does not stop the attempts."""
    BackupState(tmp_path).record_attempt(NOW)
    state = BackupState(tmp_path)

    assert not state.is_due(NOW + timedelta(minutes=29))
    assert state.is_due(NOW + timedelta(minutes=30))
    assert state.is_due(NOW - timedelta(hours=5))


def test_only_the_first_failure_of_the_day_is_shown(tmp_path: Path) -> None:
    """The next day it is shown again."""
    assert BackupState(tmp_path).record_failure(NOW)
    assert not BackupState(tmp_path).record_failure(NOW)
    assert BackupState(tmp_path).record_failure(NOW + timedelta(days=1))


@pytest.mark.parametrize("content", [b"", b"\xff", b"[]", b'{"device": 1, "tried": "x"}'])
def test_damaged_state_counts_as_empty(tmp_path: Path, content: bytes) -> None:
    """A new id is created."""
    (tmp_path / STATE_FILE).write_bytes(content)
    state = BackupState(tmp_path)

    assert state.is_due(NOW)
    assert len(state.device_id()) == 8


def test_safety_copies_keep_the_newest(tmp_path: Path) -> None:
    """The copies can be opened as backups."""
    copies, images, library = SafetyCopies(tmp_path), ImageStore(tmp_path / "images"), Library()
    copies.save(library, images, NOW)
    assert copies.list() == []
    library.add_folder(ROOT_ID, "f")

    for minute in range(KEPT_COPIES + 2):
        copies.save(library, images, NOW + timedelta(minutes=minute))

    assert [copy.moment.minute for copy in copies.list()] == [34, 33, 32]
    assert BackupArchive(copies.read(copies.list()[0])).items == library.items()
