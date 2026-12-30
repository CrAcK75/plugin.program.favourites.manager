"""Tests of the library file."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import ROOT_ID, ContentMode, MediaKind, SortMode
from resources.lib.favmanager.storage.file_lock import exclusive_lock
from resources.lib.favmanager.storage.library_json import SCHEMA_VERSION
from resources.lib.favmanager.storage.library_store import (
    BACKUP_FILE,
    DAMAGED_FILE,
    LIBRARY_FILE,
    LOCK_FILE,
    LibraryStore,
)


def make_store(folder: Path, warnings: list[str] | None = None, lock_seconds: float = 10.0) -> LibraryStore:
    """Create a store that collects its warnings."""
    collected: list[str] = [] if warnings is None else warnings
    return LibraryStore(folder, collected.append, lock_seconds)


def add_folder(store: LibraryStore, name: str) -> None:
    """Add a folder to the root with one change."""
    with store.edit() as library:
        library.add_folder(ROOT_ID, name)


def names(store: LibraryStore) -> list[str]:
    """Return the names in the root."""
    return [item.name for item in store.load().children(ROOT_ID)]


def assert_error(code: ErrorCode, action) -> None:
    """Check that an action fails with a code."""
    with pytest.raises(AddonError) as caught:
        action()
    assert caught.value.code is code


def test_load_without_files_returns_an_empty_library(tmp_path: Path) -> None:
    """Only the root exists."""
    assert [item.id for item in make_store(tmp_path / "none").load().items()] == [ROOT_ID]


def test_edit_round_trip_keeps_folders_favourites_texts_and_stamps(tmp_path: Path) -> None:
    """Everything written is read back."""
    store = make_store(tmp_path)
    with store.edit() as library:
        folder = library.add_folder(ROOT_ID, "Città è")
        library.update(folder.id, sort=SortMode.NAME, colour="ff00ff00", description="però", content=ContentMode.MIXED)
        film = library.add_favourite(folder.id, "Film", 'PlayMedia("x")', "icon.png", "fanart.jpg")
        library.update(film.id, media=MediaKind.MOVIE, year=1999)
        library.update(library.add_folder(ROOT_ID, "hidden").id, hidden=True)
        library.delete(library.add_folder(ROOT_ID, "deleted").id)
        written = library.items()

    assert store.load().items() == written
    assert "Città è" in (tmp_path / LIBRARY_FILE).read_text(encoding="utf-8")


def document(*items: object, schema: object = 1) -> bytes:
    """Build the bytes of a library file."""
    return json.dumps({"schema": schema, "items": list(items)}).encode("utf-8")


ITEM = {"id": "a", "kind": "folder", "parent": "root", "stamps": {}}


@pytest.mark.parametrize(
    "data",
    [
        b"{",
        b"\xff",
        b"[]",
        b'{"items": []}',
        document(schema="1"),
        b'{"schema": 1, "items": {}}',
        document("text"),
        document({"kind": "folder"}),
        document({"id": "", "kind": "folder"}),
        document({**ITEM, "kind": "other"}),
        document({**ITEM, "sort": "other"}),
        document({**ITEM, "content": "other"}),
        document({**ITEM, "media": 1}),
        document({**ITEM, "year": "1999"}),
        document({**ITEM, "year": True}),
        document({**ITEM, "year": -1}),
        document({**ITEM, "name": 3}),
        document({**ITEM, "hidden": 1}),
        document({**ITEM, "deleted": "true"}),
        document({**ITEM, "stamps": {"name": "x"}}),
        document(ITEM, ITEM),
    ],
)
def test_load_with_invalid_content_raises_unreadable(tmp_path: Path, data: bytes) -> None:
    """Every kind of damage is reported."""
    (tmp_path / LIBRARY_FILE).write_bytes(data)

    assert_error(ErrorCode.LIBRARY_UNREADABLE, make_store(tmp_path).load)


@pytest.mark.parametrize("schema", range(1, SCHEMA_VERSION))
def test_older_version_is_read_and_becomes_the_current_one_at_the_first_change(tmp_path: Path, schema: int) -> None:
    """Version 1 had no hidden nor deleted items, version 2 no kind, year and content."""
    (tmp_path / LIBRARY_FILE).write_bytes(document({**ITEM, "name": "old"}, schema=schema))
    store = make_store(tmp_path)

    assert names(store) == ["old"]
    assert store.load().is_shown("a")
    assert (store.load().get("a").media, store.load().get("a").content) == (MediaKind.OTHER, ContentMode.AUTO)
    add_folder(store, "new")

    assert names(store) == ["old", "new"]
    assert json.loads((tmp_path / LIBRARY_FILE).read_bytes())["schema"] == SCHEMA_VERSION


def test_newer_version_is_never_overwritten(tmp_path: Path) -> None:
    """A newer format stops both reading and changing."""
    data = document(schema=SCHEMA_VERSION + 1)
    (tmp_path / LIBRARY_FILE).write_bytes(data)
    (tmp_path / BACKUP_FILE).write_bytes(document())
    store = make_store(tmp_path)

    assert_error(ErrorCode.LIBRARY_TOO_NEW, store.load)
    assert_error(ErrorCode.LIBRARY_TOO_NEW, lambda: add_folder(store, "x"))
    assert (tmp_path / LIBRARY_FILE).read_bytes() == data
    assert (tmp_path / BACKUP_FILE).read_bytes() == document()


def test_edit_without_changes_does_not_write(tmp_path: Path) -> None:
    """An unchanged library is not saved."""
    with make_store(tmp_path).edit():
        pass

    assert not (tmp_path / LIBRARY_FILE).exists()


def test_edit_with_an_exception_does_not_write(tmp_path: Path) -> None:
    """A failed change is discarded."""
    with pytest.raises(RuntimeError), make_store(tmp_path).edit() as library:
        library.add_folder(ROOT_ID, "x")
        raise RuntimeError

    assert not (tmp_path / LIBRARY_FILE).exists()


def test_edit_keeps_the_previous_state_in_the_backup(tmp_path: Path) -> None:
    """The backup is one change behind."""
    store = make_store(tmp_path)
    add_folder(store, "one")
    previous = (tmp_path / LIBRARY_FILE).read_bytes()
    add_folder(store, "two")

    assert (tmp_path / BACKUP_FILE).read_bytes() == previous


def test_damaged_library_loads_the_backup_and_is_kept_at_the_next_change(tmp_path: Path) -> None:
    """The good copy is not replaced by the damaged file."""
    warnings: list[str] = []
    store = make_store(tmp_path, warnings)
    add_folder(store, "one")
    add_folder(store, "two")
    backup = (tmp_path / BACKUP_FILE).read_bytes()
    (tmp_path / LIBRARY_FILE).write_bytes(b"broken")

    assert names(store) == ["one"]
    assert LIBRARY_FILE in warnings[0]

    add_folder(store, "three")

    assert (tmp_path / DAMAGED_FILE).read_bytes() == b"broken"
    assert (tmp_path / BACKUP_FILE).read_bytes() == backup
    assert names(store) == ["one", "three"]


def test_both_files_damaged_raise_and_stay_unchanged(tmp_path: Path) -> None:
    """Nothing is written over unreadable data."""
    (tmp_path / LIBRARY_FILE).write_bytes(b"one")
    (tmp_path / BACKUP_FILE).write_bytes(b"two")
    store = make_store(tmp_path)

    assert_error(ErrorCode.LIBRARY_UNREADABLE, lambda: add_folder(store, "x"))
    assert (tmp_path / LIBRARY_FILE).read_bytes() == b"one"
    assert (tmp_path / BACKUP_FILE).read_bytes() == b"two"


def test_edit_with_the_lock_taken_raises_busy(tmp_path: Path) -> None:
    """Another owner makes the library busy."""
    store = make_store(tmp_path, lock_seconds=0.1)

    with exclusive_lock(tmp_path / LOCK_FILE, 1.0):
        assert_error(ErrorCode.LIBRARY_BUSY, lambda: add_folder(store, "x"))


def test_concurrent_edits_do_not_lose_changes(tmp_path: Path) -> None:
    """Four writers add all their folders."""
    store = make_store(tmp_path)

    def work(worker: int) -> None:
        for number in range(10):
            add_folder(store, f"{worker}-{number}")

    threads = [threading.Thread(target=work, args=(worker,)) for worker in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(names(store)) == 40


def test_is_intact_only_with_a_readable_library_file(tmp_path: Path) -> None:
    """The backup copy is an older content."""
    store = make_store(tmp_path)
    assert not store.is_intact()
    add_folder(store, "a")
    add_folder(store, "b")
    assert store.is_intact()
    (tmp_path / LIBRARY_FILE).write_bytes(b"{")

    assert not store.is_intact()
    assert names(store) == ["a"]


@pytest.mark.parametrize("damaged", [True, False])
def test_edit_writes_again_a_library_read_from_the_copy(tmp_path: Path, damaged: bool) -> None:
    """Also without changes, so the library file is intact from then on."""
    store = make_store(tmp_path)
    add_folder(store, "a")
    add_folder(store, "b")
    if damaged:
        (tmp_path / LIBRARY_FILE).write_bytes(b"{")
    else:
        (tmp_path / LIBRARY_FILE).unlink()
    with store.edit():
        pass

    assert store.is_intact()
    assert names(store) == ["a"]


def test_fingerprint_changes_with_the_file(tmp_path: Path) -> None:
    """Also when the file is created."""
    store = make_store(tmp_path)
    seen = [store.fingerprint()]
    for name in ("a", "b"):
        add_folder(store, name)
        seen.append(store.fingerprint())

    assert len(set(seen)) == 3
    assert store.fingerprint() == seen[-1]
