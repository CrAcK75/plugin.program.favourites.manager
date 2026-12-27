"""Tests of the image store."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import Item, Kind
from resources.lib.favmanager.storage.image_store import PREFIX, UNUSED_SECONDS, ImageStore, image_references


def test_add_and_resolve_gives_the_stored_file(tmp_path: Path) -> None:
    """The reference leads to the saved content."""
    store = ImageStore(tmp_path / "images")

    reference = store.add(b"data", "png")

    assert reference.startswith(PREFIX)
    assert Path(store.resolve(reference)).read_bytes() == b"data"


def test_add_the_same_content_twice_saves_it_once(tmp_path: Path) -> None:
    """The name depends only on the content."""
    store = ImageStore(tmp_path)

    assert store.add(b"data", "jpg") == store.add(b"data", "jpg")
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize(("data", "extension"), [(b"", "png"), (b"data", "exe"), (b"data", ".png")])
def test_add_with_invalid_input_raises(tmp_path: Path, data: bytes, extension: str) -> None:
    """Empty content and unsupported extensions are refused."""
    with pytest.raises(AddonError) as caught:
        ImageStore(tmp_path).add(data, extension)

    assert caught.value.code is ErrorCode.IMAGE_UNREADABLE


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        ("special://home/x.png", "special://home/x.png"),
        ("DefaultFolder.png", "DefaultFolder.png"),
        ("image:../x.png", ""),
    ],
)
def test_resolve_with_other_texts(tmp_path: Path, reference: str, expected: str) -> None:
    """Other paths pass through and unsafe references disappear."""
    assert ImageStore(tmp_path).resolve(reference) == expected


def test_clean_deletes_only_old_and_unused_files(tmp_path: Path) -> None:
    """The images in use and the ones just added stay; adding an old one again makes it new."""
    store = ImageStore(tmp_path)
    used, unused, added_again, new = (store.add(data, "png") for data in (b"1", b"2", b"3", b"4"))
    now = time.time()
    two_days_ago = now - 2 * UNUSED_SECONDS
    (tmp_path / "interrupted.png.tmp").write_bytes(b"")
    for path in tmp_path.iterdir():
        if path != Path(store.resolve(new)):
            os.utime(path, (two_days_ago, two_days_ago))
    store.add(b"3", "png")

    assert store.clean({used}, now) == 2
    assert [store.contains(reference) for reference in (used, unused, added_again, new)] == [True, False, True, True]


def test_clean_without_images(tmp_path: Path) -> None:
    """The folder is created only at the first image."""
    assert ImageStore(tmp_path / "images").clean(set(), 0) == 0


def test_image_references_are_only_the_stored_ones() -> None:
    """Icons and backgrounds, without other paths and invalid references."""
    first, second = (f"{PREFIX}{digit * 64}.png" for digit in "ab")
    items = [
        Item("1", Kind.FAVOURITE, icon=first, fanart="http://host/a.png"),
        Item("2", Kind.FOLDER, icon=first, fanart=second),
        Item("3", Kind.FOLDER, icon=f"{PREFIX}../x.png"),
    ]

    assert image_references(items) == {first, second}
