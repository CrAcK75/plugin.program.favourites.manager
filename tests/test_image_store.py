"""Tests of the image store."""

from __future__ import annotations

from pathlib import Path

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.storage.image_store import PREFIX, ImageStore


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
