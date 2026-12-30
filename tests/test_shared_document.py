"""Tests of the document shared by the devices and of what each device remembers of it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.shared_document import (
    FORMAT,
    HISTORY_LENGTH,
    SharedDocument,
    dump_document,
    load_document,
    next_version,
)
from resources.lib.favmanager.storage.sync_state import BASE_FILE, DAY_SECONDS, LEFTOVERS_FILE, SyncState


@pytest.fixture
def document() -> SharedDocument:
    """Return a document with one favourite."""
    library = Library()
    library.add_favourite(ROOT_ID, "Città", "cmd")
    return next_version(None, library.items())


def test_a_document_is_read_back(document: SharedDocument) -> None:
    """Items, revision and history."""
    assert load_document(dump_document(document)) == document


def test_a_document_of_the_older_version_is_read(document: SharedDocument) -> None:
    """Format 1 had the library of version 2, with the same items."""
    data = json.loads(dump_document(document))
    assert (data["format"], data["library"]["schema"]) == (2, 3)
    old = {**data, "format": 1, "library": {**data["library"], "schema": 2}}

    assert load_document(json.dumps(old).encode()) == document


def test_every_version_continues_the_history(document: SharedDocument) -> None:
    """Up to a maximum length; every version has its own id."""
    second = next_version(document, document.items)
    assert (second.revision, second.history) == (2, (document.id, second.id))
    for _ in range(HISTORY_LENGTH):
        second = next_version(second, [])

    assert len(second.history) == HISTORY_LENGTH == len(set(second.history))
    assert document.id not in second.history


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"format": FORMAT + 1}, ErrorCode.SYNC_TOO_NEW),
        ({"library": {"schema": 99, "items": []}}, ErrorCode.SYNC_TOO_NEW),
        ({"format": "1"}, ErrorCode.SYNC_DAMAGED),
        ({"revision": 0}, ErrorCode.SYNC_DAMAGED),
        ({"history": []}, ErrorCode.SYNC_DAMAGED),
        ({"history": ["x"]}, ErrorCode.SYNC_DAMAGED),
        ({"library": None}, ErrorCode.SYNC_DAMAGED),
        ({"library": {"schema": 2, "items": [{}]}}, ErrorCode.SYNC_DAMAGED),
    ],
)
def test_wrong_documents(document: SharedDocument, changes: dict[str, object], code: ErrorCode) -> None:
    """A newer version is told from a damaged one."""
    data = {**json.loads(dump_document(document)), **changes}
    with pytest.raises(AddonError) as caught:
        load_document(json.dumps(data).encode())

    assert caught.value.code is code


@pytest.mark.parametrize("data", [b"", b"{", b"[]", b"\xff", b"null"])
def test_damaged_files(data: bytes) -> None:
    """Empty, cut or foreign content."""
    with pytest.raises(AddonError) as caught:
        load_document(data)

    assert caught.value.code is ErrorCode.SYNC_DAMAGED


def test_base_is_remembered(tmp_path: Path, document: SharedDocument) -> None:
    """A missing or damaged file counts as no base."""
    state = SyncState(tmp_path)
    assert state.base_of(document) is None
    state.save_base(document)
    assert SyncState(tmp_path).base_of(next_version(document, [])) == document
    assert state.base_of(next_version(None, [])) is None

    (tmp_path / BASE_FILE).write_bytes(b"{")
    assert state.base_of(document) is None


def test_the_base_before_the_last_one_is_remembered(tmp_path: Path, document: SharedDocument) -> None:
    """Another device can continue from there; saving the same document again does not forget it."""
    state = SyncState(tmp_path)
    mine, other = next_version(document, []), next_version(document, document.items)
    for saved in (document, mine, mine):
        state.save_base(saved)

    assert state.base_of(mine) == mine
    assert state.base_of(other) == document


def test_unused_files_are_deleted_after_one_day(tmp_path: Path) -> None:
    """Counting from when this device saw them; a file used again starts from the beginning."""
    state = SyncState(tmp_path)
    assert state.cleaning_is_due(1000)
    assert state.abandoned(["a", "b"], 1000) == []
    assert not state.cleaning_is_due(1000 + DAY_SECONDS - 1)
    assert state.cleaning_is_due(1000 + DAY_SECONDS)

    assert state.abandoned(["a", "c"], 1000 + DAY_SECONDS) == ["a"]
    assert state.abandoned(["b", "c"], 1001 + DAY_SECONDS) == []


def test_unused_files_with_a_clock_that_goes_back(tmp_path: Path) -> None:
    """The count starts again instead of stopping, and a damaged state is an empty one."""
    state = SyncState(tmp_path)
    state.abandoned(["a"], 9_000_000)
    assert state.cleaning_is_due(1000)
    assert state.abandoned(["a"], 1000) == []
    assert state.abandoned(["a"], 1000 + DAY_SECONDS) == ["a"]

    (tmp_path / LEFTOVERS_FILE).write_text("[]")
    assert state.cleaning_is_due(1000)
