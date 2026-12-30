"""Tests of the synchronization of several devices through the same folder."""

from __future__ import annotations

import json
import random
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ftp_server import HOST, PASSWORD, USER, LocalFtpServer
from memory_folder import MemoryFolder
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import ROOT_ID, Item, MediaKind
from resources.lib.favmanager.model.section import section_id
from resources.lib.favmanager.remote.ftp_folder import FtpFolder, FtpServer
from resources.lib.favmanager.remote.remote_folder import RemoteFolder
from resources.lib.favmanager.remote.shared_folder import DOCUMENT, PREVIOUS
from resources.lib.favmanager.remote.synchronizer import ATTEMPTS, LocalFiles, Outcome, Synchronizer
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.library_store import BACKUP_FILE, LIBRARY_FILE, LibraryStore
from resources.lib.favmanager.storage.safety_copies import SafetyCopies
from resources.lib.favmanager.storage.shared_document import load_document
from resources.lib.favmanager.storage.sync_state import BASE_FILE
from test_merge import change_at_random


class Device:
    """A device with its own data folder."""

    def __init__(self, profile: Path, remote: RemoteFolder) -> None:
        self.profile = profile
        self.profile.mkdir()
        self.remote = remote
        self.store = LibraryStore(profile, lambda text: None)
        self.images = ImageStore(profile / "images")
        self.log: list[str] = []
        self.now = datetime(2026, 12, 27, 10)

    def sync(self) -> Outcome:
        """Synchronize once."""
        local = LocalFiles(self.profile, self.store, self.images)
        return Synchronizer(local, self.remote, self._write_log, lambda: self.now).run()

    def add(self, name: str, parent: str = ROOT_ID) -> str:
        """Add a favourite and return its id."""
        with self.store.edit() as library:
            return library.add_favourite(parent, name, f"cmd-{name}").id

    def update(self, item_id: str, **changes: object) -> None:
        """Change an item."""
        with self.store.edit() as library:
            library.update(item_id, **changes)

    def delete(self, item_id: str, purge: bool = False) -> None:
        """Delete an item, for good when asked."""
        with self.store.edit() as library:
            library.delete(item_id)
            if purge:
                library.purge([item_id])

    def items(self) -> list[Item]:
        """Return the content of the library."""
        return self.store.load().items()

    def names(self) -> list[str]:
        """Return the names of the items out of the trash, in alphabetical order."""
        return sorted(item.name for item in self.store.load().descendants(ROOT_ID))

    def _write_log(self, text: str, *values: object) -> None:
        self.log.append(text % values)


@pytest.fixture
def folder() -> MemoryFolder:
    """Return the destination, empty."""
    return MemoryFolder()


@pytest.fixture
def devices(tmp_path: Path, folder: MemoryFolder) -> list[Device]:
    """Return three devices that use the same destination."""
    return [Device(tmp_path / name, folder) for name in ("a", "b", "c")]


def settle(devices: list[Device]) -> None:
    """Synchronize every device twice, then check that they are equal and that nothing else is written."""
    for device in [*devices, *devices]:
        device.sync()
    assert all(device.items() == devices[0].items() for device in devices)
    operations = devices[0].remote.operations if isinstance(devices[0].remote, MemoryFolder) else []
    operations.clear()
    written = [device.store.fingerprint() for device in devices]
    assert not any(device.sync().changed for device in devices)
    assert set(operations) <= {"read"}
    assert [device.store.fingerprint() for device in devices] == written


def test_first_synchronization_joins_the_libraries(devices: list[Device]) -> None:
    """Nobody loses anything, whoever starts."""
    for device, name in zip(devices, "abc"):
        device.add(name)
    settle(devices)

    assert devices[0].names() == ["a", "b", "c"]


def test_changes_reach_every_device(devices: list[Device]) -> None:
    """Changes made together on different items or fields, deletions and restores."""
    first, second, third = (devices[0].add(name) for name in "abc")
    settle(devices)
    devices[0].update(first, name="A")
    devices[1].update(first, colour="ff112233")
    devices[1].delete(second)
    devices[2].delete(third, purge=True)
    settle(devices)

    library = devices[2].store.load()
    assert devices[0].names() == ["A"]
    assert library.get(first).colour == "ff112233"
    assert library.is_trashed(second)
    assert not library.contains(third)

    with devices[2].store.edit() as library:
        library.restore(second)
    settle(devices)
    assert devices[0].names() == ["A", "b"]


def test_the_same_section_on_two_devices_is_one(devices: list[Device]) -> None:
    """Its content is joined."""
    section = section_id("plugin.video.example")
    for device, name in zip(devices, "abc"):
        with device.store.edit() as library:
            library.ensure_folder(section, "Example", "icon.png")
        device.add(name, section)
    settle(devices)

    assert devices[0].names() == ["Example", "a", "b", "c"]


def test_a_conflict_is_logged_without_private_values(devices: list[Device]) -> None:
    """A command can contain credentials."""
    item = devices[0].add("a")
    settle(devices)
    devices[0].update(item, name="first", command="http://user:secret@host")
    devices[1].update(item, name="second", command="other")
    settle(devices)

    assert devices[0].names() == ["second"]
    log = "\n".join(line for device in devices for line in device.log)
    assert f"Conflict on name of {item}: discarded first" in log
    assert f"Conflict on command of {item}: discarded (private)" in log
    assert "secret" not in log


def test_a_device_away_for_long_applies_the_removals(devices: list[Device]) -> None:
    """What was removed for good in the meantime disappears there too, unless it was changed there."""
    first, second = (devices[0].add(name) for name in "ab")
    settle(devices)
    devices[2].update(second, name="B")
    for item in (first, second):
        devices[0].delete(item, purge=True)
    for number in range(20):
        devices[0].add(f"n{number}")
        devices[0].sync()
    settle(devices)

    assert [name for name in devices[1].names() if not name.startswith("n")] == ["B"]


@pytest.mark.parametrize("lost", [[BASE_FILE], [LIBRARY_FILE], [LIBRARY_FILE, BACKUP_FILE]])
def test_a_device_that_lost_its_files_deletes_nothing(devices: list[Device], lost: list[str]) -> None:
    """Missing files are not a deletion made by the user."""
    for name in "abc":
        devices[0].add(name)
    settle(devices)
    for name in lost:
        (devices[1].profile / name).unlink(missing_ok=True)
    devices[1].sync()
    settle(devices)

    assert devices[0].names() == ["a", "b", "c"]


def test_an_emptied_destination_is_filled_again(devices: list[Device], folder: MemoryFolder) -> None:
    """A missing document never deletes the favourites of the devices."""
    devices[0].add("a")
    settle(devices)
    folder.files.clear()
    settle(devices)

    assert devices[2].names() == ["a"]


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", ErrorCode.SYNC_DAMAGED),
        (b"{", ErrorCode.SYNC_DAMAGED),
        (b'{"format": 9}', ErrorCode.SYNC_TOO_NEW),
    ],
)
def test_an_unusable_document_stops_everything(devices: list[Device], folder: MemoryFolder, content: bytes, code: ErrorCode) -> None:
    """Nothing is written, neither there nor here."""
    devices[0].add("a")
    settle(devices)
    folder.files[DOCUMENT] = content
    devices[0].add("b")
    remote, local = dict(folder.files), devices[0].items()
    with pytest.raises(AddonError) as caught:
        devices[0].sync()

    assert caught.value.code is code
    assert (folder.files, devices[0].items()) == (remote, local)


def test_an_interruption_at_any_point_loses_nothing(tmp_path: Path) -> None:
    """The connection breaks before each operation of a synchronization in turn; the next one completes it."""
    interruptions = 0
    for step in range(100):
        folder = MemoryFolder()
        devices = [Device(tmp_path / f"{name}{step}", folder) for name in "ab"]
        common = devices[0].add("common")
        settle(devices)
        devices[0].add("a")
        devices[0].update(common, icon=devices[0].images.add(b"image", "png"))
        devices[1].add("b")
        devices[1].sync()
        remaining = iter(range(step))

        def interrupt(operation: str, name: str, remaining: Iterator[int] = remaining) -> None:
            if next(remaining, None) is None:
                raise AddonError(ErrorCode.REMOTE_UNREACHABLE, name)

        folder.before = interrupt
        try:
            devices[0].sync()
            completed = True
        except AddonError:
            completed = False
            interruptions += 1
        folder.before = lambda operation, name: None
        assert {"a", "common"} <= set(devices[0].names())
        settle(devices)
        assert devices[1].names() == ["a", "b", "common"]
        assert devices[1].images.contains(devices[1].store.load().get(common).icon)
        if completed:
            break

    assert interruptions > 5


@pytest.mark.parametrize("moment", range(1, 12))
def test_another_device_writes_during_a_synchronization(devices: list[Device], folder: MemoryFolder, moment: int) -> None:
    """Whatever the moment, no change is lost: also in the last instant, when one version replaces the other."""
    common = devices[0].add("common")
    settle(devices)
    devices[0].add("a")
    devices[0].update(common, name="COMMON")
    devices[1].add("b")
    devices[1].delete(common)
    left = [moment]

    def act(operation: str, name: str) -> None:
        left[0] -= 1
        if left[0] == 0:
            devices[1].sync()

    folder.before = act
    devices[0].sync()
    folder.before = lambda operation, name: None
    settle(devices)

    assert devices[2].names() == ["COMMON", "a", "b"]


def test_a_version_written_over_is_recovered(devices: list[Device], folder: MemoryFolder) -> None:
    """Two devices read the same version and write together: the first one repeats its changes."""
    devices[0].add("common")
    settle(devices)
    before = dict(folder.files)
    devices[0].add("a")
    devices[0].sync()
    devices[2].sync()
    lost = dict(folder.files)
    folder.files = dict(before)
    devices[1].add("b")
    devices[1].sync()
    assert load_document(lost[DOCUMENT]).id not in load_document(folder.files[DOCUMENT]).history
    settle(devices)

    assert devices[1].names() == ["a", "b", "common"]


def test_devices_that_never_stop_writing(devices: list[Device], folder: MemoryFolder) -> None:
    """After some attempts the synchronization gives up, without changing this device."""
    devices[0].add("a")
    counter = iter(range(1000))

    def act(operation: str, name: str) -> None:
        if operation == "read" and name == DOCUMENT:
            devices[1].add(f"n{next(counter)}")
            devices[1].sync()

    folder.before = act
    with pytest.raises(AddonError) as caught:
        devices[0].sync()

    assert caught.value.code is ErrorCode.SYNC_BUSY
    assert next(counter) == 2 * ATTEMPTS
    assert devices[0].names() == ["a"]


def test_changes_made_during_a_synchronization_stay(devices: list[Device], folder: MemoryFolder) -> None:
    """The user keeps using the addon while the network answers; the next synchronization sends them."""
    item = devices[0].add("a")
    settle(devices)
    devices[1].add("b")
    devices[1].sync()

    def act(operation: str, name: str) -> None:
        devices[0].update(item, name="A")

    folder.before = act
    devices[0].sync()
    folder.before = lambda operation, name: None
    assert devices[0].names() == ["A", "b"]
    settle(devices)

    assert devices[1].names() == ["A", "b"]


def test_many_deletions_save_a_safety_copy(devices: list[Device]) -> None:
    """Only on the devices that receive them, and only when they are many."""
    items = [devices[0].add(f"n{number:02}") for number in range(15)]
    settle(devices)
    devices[0].delete(items[0])
    devices[0].sync()
    outcome = devices[1].sync()
    assert (outcome.losses.count, SafetyCopies(devices[1].profile).list()) == (1, [])

    for item in items[1:11]:
        devices[0].delete(item, purge=True)
    assert not devices[0].sync().losses.are_many
    outcome = devices[1].sync()

    assert (outcome.changed, outcome.losses.count, outcome.losses.are_many) == (True, 10, True)
    assert len(SafetyCopies(devices[1].profile).list()) == 1
    assert SafetyCopies(devices[0].profile).list() == []


def test_a_safety_copy_that_fails_stops_the_deletions(devices: list[Device], monkeypatch: pytest.MonkeyPatch) -> None:
    """The library stays as it was."""
    item = devices[0].add("a")
    settle(devices)
    devices[0].delete(item)
    devices[0].sync()

    def fail(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(SafetyCopies, "save", fail)
    with pytest.raises(AddonError) as caught:
        devices[1].sync()

    assert caught.value.code is ErrorCode.BACKUP_NOT_SAVED
    assert devices[1].names() == ["a"]


def test_unused_images_are_deleted_from_the_destination(devices: list[Device], folder: MemoryFolder) -> None:
    """The first synchronization that sees them unused waits for one day; a lost image is sent again."""
    old, new = (devices[0].images.add(data, "png") for data in (b"old", b"new"))
    item = devices[0].add("a")
    devices[0].update(item, icon=old)
    settle(devices)
    devices[0].update(item, icon=new)
    settle(devices)
    assert len(folder.files) == 4
    for _ in range(2):
        devices[0].now += timedelta(days=1)
        folder.files.pop(next(name for name in folder.files if new[6:] in name))
        devices[0].sync()

    assert sorted(folder.files) == sorted([DOCUMENT, PREVIOUS, next(name for name in folder.files if new[6:] in name)])


def test_a_cleaning_that_fails_does_not_fail_the_synchronization(devices: list[Device], folder: MemoryFolder) -> None:
    """The changes are already written: the failure is only logged."""
    devices[0].add("a")

    def refuse(operation: str, name: str) -> None:
        # Without images, only the cleaning lists the files.
        if operation == "list":
            raise AddonError(ErrorCode.REMOTE_UNREACHABLE, name)

    folder.before = refuse
    devices[0].sync()

    assert any(line.startswith("The destination was not cleaned") for line in devices[0].log)
    assert load_document(folder.files[DOCUMENT]).items == devices[0].items()
    assert (devices[0].profile / BASE_FILE).is_file()


@pytest.mark.parametrize("seed", range(25))
def test_random_changes_on_three_devices(devices: list[Device], folder: MemoryFolder, seed: int) -> None:
    """Whatever they do and whenever they synchronize, also while another one writes: at the end they are equal."""
    chance = random.Random(seed)

    def act(operation: str, name: str) -> None:
        if chance.random() < 0.05:
            chance.choice(devices).sync()

    folder.before = act
    for _ in range(60):
        device = chance.choice(devices)
        with device.store.edit() as library:
            change_at_random(chance, library)
        if chance.random() < 0.4:
            device.sync()
    folder.before = lambda operation, name: None
    settle(devices)


def test_through_an_ftp_server(tmp_path: Path) -> None:
    """With a server that does not replace files with a rename."""
    home = tmp_path / "home"
    home.mkdir()
    with LocalFtpServer(home, replaces_files=False) as server:
        access = FtpServer(HOST, server.port, USER, PASSWORD, "kodi")
        devices = [Device(tmp_path / name, FtpFolder(access)) for name in ("a", "b")]
        first = devices[0].add("a")
        devices[0].update(first, icon=devices[0].images.add(b"image", "png"))
        devices[1].add("b")
        settle(devices)
        devices[1].delete(first)
        settle(devices)
        for device in devices:
            device.remote.close()

    assert devices[0].names() == ["b"]
    assert devices[1].images.contains(devices[1].store.load().trash()[0].icon)
    assert not [path.name for path in (home / "kodi").iterdir() if path.name.endswith(".part")]


def test_the_document_of_the_older_version_is_joined_and_written_again(devices: list[Device], folder: MemoryFolder) -> None:
    """It stays as it is until something changes; then the devices that were not updated can no longer read it."""
    first = devices[0].add("a")
    settle(devices)
    data = json.loads(folder.files[DOCUMENT])
    old = json.dumps({**data, "format": 1, "library": {**data["library"], "schema": 2}}).encode()
    folder.files[DOCUMENT] = old
    settle(devices)
    assert folder.files[DOCUMENT] == old

    devices[0].update(first, media=MediaKind.MOVIE, year=1999)
    devices[1].update(first, name="A")
    settle(devices)

    item = devices[2].store.load().get(first)
    assert (item.name, item.media, item.year) == ("A", MediaKind.MOVIE, 1999)
    assert json.loads(folder.files[DOCUMENT])["format"] == 2
