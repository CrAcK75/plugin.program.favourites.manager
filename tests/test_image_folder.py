"""Tests of the command with which an addon tells where the images of its favourites are now."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager.features.sync import AutomaticSync
from resources.lib.favmanager.formats.image_folder import ImageFolder, parse_image_folder
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.main import run
from resources.lib.favmanager.model.item import ROOT_ID, Item
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings
from test_sync import OtherDevice

TARGETS = '["plugin://plugin.video.films/series/one/", "plugin://plugin.video.films/play/one/"]'
NEW = "https://cdn.new.example/images/"
OLD = "https://cdn.old.example/images/"
SERIES = 'ActivateWindow(10025,"plugin://plugin.video.films/series/one/abc",return)'
FILM = 'PlayMedia("plugin://plugin.video.films/play/one/abc")'


def declare(targets: str = TARGETS, folder: str = NEW) -> None:
    """Run the command as Kodi does for another addon."""
    run(["plugin://plugin.program.favourites.manager/image-folder", "-1", f"?{urlencode({'targets': targets, 'folder': folder})}"])


def add(name: str, command: str, icon: str, fanart: str = "") -> None:
    """Add a favourite to this device."""
    with library_store().edit() as library:
        library.add_favourite(ROOT_ID, name, command, icon, fanart)


def stored(library: Library | None = None) -> dict[str, Item]:
    """Return the favourites out of the trash by name."""
    return {item.name: item for item in (library or library_store().load()).children(ROOT_ID)}


@pytest.fixture
def share(kodi: FakeKodi, vfs: FakeVfs) -> FakeVfs:
    """Turn on the synchronization through a share."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    kodi.sync_enabled = True
    return vfs


def test_only_the_images_of_the_declared_favourites_change(kodi: FakeKodi) -> None:
    add("series", SERIES, f"{OLD}a.webp", f"{OLD}b.webp?size=1")
    add("film", FILM, f"{OLD}c.webp")
    add("other source", FILM.replace("/one/", "/two/"), f"{OLD}d.webp")
    add("other addon", FILM.replace("films", "other"), f"{OLD}e.webp")
    add("chosen by the user", FILM, "https://pictures.example/mine/f.jpg")
    add("copied", FILM, f"image:{'0' * 64}.jpg")

    declare()

    items = stored()
    assert {name: item.icon for name, item in items.items()} == {
        "series": f"{NEW}a.webp",
        "film": f"{NEW}c.webp",
        "other source": f"{OLD}d.webp",
        "other addon": f"{OLD}e.webp",
        "chosen by the user": "https://pictures.example/mine/f.jpg",
        "copied": f"image:{'0' * 64}.jpg",
    }
    assert items["series"].fanart == f"{NEW}b.webp?size=1"
    assert kodi.notifications == kodi.questions == []
    assert not any("example" in line for line in kodi.log)


def test_current_addresses_are_not_written_again(kodi: FakeKodi, share: FakeVfs) -> None:
    add("film", FILM, f"{NEW}c.webp")
    before = library_store().fingerprint()

    declare()

    assert library_store().fingerprint() == before
    assert list(share.root.iterdir()) == []


def test_favourite_deleted_on_another_device_does_not_come_back(kodi: FakeKodi, share: FakeVfs, tmp_path: Path) -> None:
    add("film", FILM, f"{OLD}c.webp")
    add("series", SERIES, f"{OLD}a.webp")
    AutomaticSync(0).step(0, False)
    other = OtherDevice(tmp_path / "other", share)
    other.sync()
    with other.store.edit() as library:
        library.delete(stored(library)["film"].id)
    other.sync()

    declare()
    AutomaticSync(0).step(0, False)
    other.sync()

    assert {name: item.icon for name, item in stored().items()} == {"series": f"{NEW}a.webp"}
    assert {name: item.icon for name, item in stored(other.store.load()).items()} == {"series": f"{NEW}a.webp"}


def test_nothing_changes_when_the_synchronization_fails(kodi: FakeKodi, share: FakeVfs) -> None:
    add("film", FILM, f"{OLD}c.webp")
    share.online = False

    declare()

    assert stored()["film"].icon == f"{OLD}c.webp"
    assert kodi.notifications == []


@pytest.mark.parametrize(
    ("targets", "folder"),
    [
        ("", NEW),
        ("{", NEW),
        ("[]", NEW),
        ("[1]", NEW),
        ('"plugin://plugin.video.films/"', NEW),
        ('["plugin://"]', NEW),
        ('["plugin:///"]', NEW),
        ('["plugin://plugin.video.films/play"]', NEW),
        ('["https://site.example/"]', NEW),
        (json.dumps(["plugin://plugin.video.films/"] * 21), NEW),
        (TARGETS, ""),
        (TARGETS, "https://cdn.new.example/images"),
        (TARGETS, "https:///images/"),
        (TARGETS, "https://[/images/"),
        (TARGETS, "https://cdn.new.example/?a=/"),
        (TARGETS, "special://home/images/"),
    ],
)
def test_invalid_declaration_changes_nothing(kodi: FakeKodi, targets: str, folder: str) -> None:
    add("film", FILM, f"{OLD}c.webp")

    declare(targets, folder)

    assert parse_image_folder({"targets": targets, "folder": folder}) is None
    assert stored()["film"].icon == f"{OLD}c.webp"


@pytest.mark.parametrize("image", ["", "movie.png", "https://cdn.old.example/images/", "https://[/images/a.jpg", "special://home/images/a.jpg"])
def test_image_that_the_addon_did_not_give_stays(image: str) -> None:
    assert ImageFolder(("plugin://plugin.video.films/",), NEW).current_image(image) == image
