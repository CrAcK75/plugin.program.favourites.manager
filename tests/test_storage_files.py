"""Tests of the file lock and of the atomic writes."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from resources.lib.favmanager.storage import atomic_file
from resources.lib.favmanager.storage.file_lock import exclusive_lock

WRITERS = 4
WRITES = 25


def test_locked_writers_lose_no_change_and_readers_never_see_a_partial_file(tmp_path: Path):
    path = tmp_path / "counter"
    atomic_file.write_bytes(path, b"0")
    finished = threading.Event()
    wrong_reads: list[bytes] = []

    def write() -> None:
        for _ in range(WRITES):
            with exclusive_lock(tmp_path / "lock", 30):
                atomic_file.write_bytes(path, str(int(atomic_file.read_bytes(path)) + 1).encode())

    def read() -> None:
        while not finished.is_set():
            data = atomic_file.read_bytes(path)
            if not data.isdigit():
                wrong_reads.append(data)

    reader = threading.Thread(target=read)
    writers = [threading.Thread(target=write) for _ in range(WRITERS)]
    reader.start()
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join()
    finished.set()
    reader.join()

    assert atomic_file.read_bytes(path) == str(WRITERS * WRITES).encode()
    assert wrong_reads == []


def test_exclusive_lock_when_taken_raises_and_is_free_afterwards(tmp_path: Path):
    path = tmp_path / "lock"
    with exclusive_lock(path, 1), pytest.raises(TimeoutError), exclusive_lock(path, 0.1):
        pass

    with exclusive_lock(path, 0.1):
        assert path.exists()


def test_write_bytes_replaces_the_file_and_leaves_no_temporary(tmp_path: Path):
    path = tmp_path / "data"
    atomic_file.write_bytes(path, b"old")
    atomic_file.write_bytes(path, b"new")

    assert path.read_bytes() == b"new"
    assert [entry.name for entry in tmp_path.iterdir()] == ["data"]
