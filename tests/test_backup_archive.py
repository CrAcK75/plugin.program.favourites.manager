"""Tests of the zip of a backup."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.model.item import ROOT_ID, MediaKind
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.backup_archive import LIBRARY_ENTRY, BackupArchive, create_backup
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.library_json import SCHEMA_VERSION, dump_library

LIBRARY = dump_library(Library())
IMAGE = b"picture"
IMAGE_NAME = f"images/{hashlib.sha256(IMAGE).hexdigest()}.png"


def make_zip(*entries: tuple[str, bytes], compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    """Create a zip."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def test_round_trip_keeps_the_items_and_the_images_in_use(tmp_path: Path) -> None:
    """Images no item uses, or that are no longer on the disk, are left out."""
    images = ImageStore(tmp_path)
    used = images.add(IMAGE, "png")
    images.add(b"unused", "png")
    library = Library()
    folder = library.add_folder(ROOT_ID, "Città")
    library.update(folder.id, icon=used, fanart="image:" + "0" * 64 + ".png")
    film = library.add_favourite(folder.id, "Film", "PlayMedia(x)", icon="https://host/x.png")
    library.update(film.id, hidden=True, media=MediaKind.MOVIE, year=1999)
    library.delete(folder.id)

    archive = BackupArchive(create_backup(library, images))

    assert archive.items == library.items()
    assert list(archive.images()) == [(IMAGE, "png")]


@pytest.mark.parametrize("schema", range(1, SCHEMA_VERSION))
def test_backup_of_an_older_version_is_still_valid(schema: int) -> None:
    """The backups made before the trash, or the kind of the favourites, existed can be restored."""
    old = json.dumps({"schema": schema, "items": [{"id": "a", "kind": "folder", "parent": "root", "stamps": {}}]}).encode()

    assert [item.id for item in BackupArchive(make_zip((LIBRARY_ENTRY, old))).items] == ["a"]


def test_valid_zip() -> None:
    """The names and the images are checked."""
    archive = BackupArchive(make_zip((LIBRARY_ENTRY, LIBRARY), (IMAGE_NAME, IMAGE)))

    assert [item.id for item in archive.items] == [ROOT_ID]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not a zip",
        make_zip(("other.txt", b"")),
        make_zip((LIBRARY_ENTRY, b"{")),
        make_zip((LIBRARY_ENTRY, LIBRARY), ("../evil.py", b"x")),
        make_zip((LIBRARY_ENTRY, LIBRARY), ("images/../../evil.png", b"x")),
        make_zip((LIBRARY_ENTRY, LIBRARY), ("settings.xml", b"x")),
        make_zip((LIBRARY_ENTRY, LIBRARY), (IMAGE_NAME, b"another picture")),
        make_zip((LIBRARY_ENTRY, LIBRARY), compression=zipfile.ZIP_BZIP2),
        make_zip((LIBRARY_ENTRY, LIBRARY), (IMAGE_NAME, IMAGE))[:-40],
        make_zip((LIBRARY_ENTRY, LIBRARY), compression=zipfile.ZIP_STORED).replace(b'"schema"', b'"schemx"', 1),
    ],
)
def test_invalid_zip_is_refused(data: bytes) -> None:
    """Wrong files, names, content, compression and checksums."""
    with pytest.raises(AddonError) as caught:
        BackupArchive(data)

    assert caught.value.code is ErrorCode.BACKUP_INVALID


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_duplicate_names_are_refused() -> None:
    """A zip can contain the same name twice."""
    with pytest.raises(AddonError) as caught:
        BackupArchive(make_zip((LIBRARY_ENTRY, LIBRARY), (LIBRARY_ENTRY, LIBRARY)))

    assert caught.value.code is ErrorCode.BACKUP_INVALID


def test_too_big_image_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """The size is checked before the content is read."""
    monkeypatch.setattr("resources.lib.favmanager.storage.backup_archive.MAX_BYTES", 3)

    with pytest.raises(AddonError) as caught:
        BackupArchive(make_zip((LIBRARY_ENTRY, LIBRARY), (IMAGE_NAME, IMAGE)))

    assert caught.value.code is ErrorCode.BACKUP_INVALID


def test_newer_schema_has_its_own_error() -> None:
    """The user has to update the addon."""
    newer = json.dumps({"schema": 999, "items": []}).encode()

    with pytest.raises(AddonError) as caught:
        BackupArchive(make_zip((LIBRARY_ENTRY, newer), ("new-file.bin", b"x")))

    assert caught.value.code is ErrorCode.LIBRARY_TOO_NEW
