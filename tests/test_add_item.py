"""Tests of the addition of Kodi items."""

from __future__ import annotations

from typing import Any

import pytest

from conftest import FakeKodi, FakeListItem
from resources.lib.favmanager.features.add_item import add_from_context, candidate_from_item
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.model.item import ROOT_ID

HOME = 10000
MUSIC = 10502


def make_item(path: str, label: str = "Name", folder: bool = False) -> Any:
    """Create a list item."""
    item = FakeListItem(label, path=path)
    item.folder = folder
    return item


@pytest.mark.parametrize(
    ("path", "folder", "command"),
    [
        ("favourites://PlayMedia%28%22x%22%29/", False, 'PlayMedia("x")'),
        ("plugin://x/dir/", True, 'ActivateWindow(10025,"plugin://x/dir/",return)'),
        ("script://script.x/", False, 'RunScript("script.x")'),
        ("addons://user/plugin.video.x", False, 'RunAddon("plugin.video.x")'),
        ("androidapp://sources/apps/com.x", False, 'StartAndroidActivity("com.x")'),
        ("videodb://movies/titles/1", False, 'PlayMedia("videodb://movies/titles/1")'),
        ("musicdb://songs/1.mp3", False, 'PlayMedia("musicdb://songs/1.mp3")'),
        ("smb://a/b.JPG", False, 'ShowPicture("smb://a/b.JPG")'),
        ('pvr://channels/tv/a"b.pvr', False, 'PlayMedia("pvr://channels/tv/a\\"b.pvr")'),
    ],
)
def test_command_of_every_rule(path: str, folder: bool, command: str) -> None:
    """Each kind of path has its command."""
    candidate = candidate_from_item(make_item(path, folder=folder), HOME)

    assert candidate is not None
    assert candidate.command == command


def test_database_items_use_the_file_of_their_tag() -> None:
    """The real file is preferred to the database path."""
    video = make_item("videodb://movies/1")
    video.video.file = "smb://a/film.mkv"
    music = make_item("musicdb://songs/1")
    music.music.file = "smb://a/song.mp3"

    assert candidate_from_item(video, HOME).command == 'PlayMedia("smb://a/film.mkv")'  # type: ignore[union-attr]
    assert candidate_from_item(music, HOME).command == 'PlayMedia("smb://a/song.mp3")'  # type: ignore[union-attr]


@pytest.mark.parametrize("path", ["", "addons://user"])
def test_items_without_command_give_nothing(path: str) -> None:
    """No path or no addon id."""
    assert candidate_from_item(make_item(path), HOME) is None


@pytest.mark.parametrize(
    ("path", "window_id", "window"),
    [
        ("musicdb://artists/", HOME, MUSIC),
        ("plugin://plugin.video.x/", HOME, 10025),
        ("addons://sources/", HOME, 10040),
        ("plugin://plugin.video.x/", MUSIC, MUSIC),
    ],
)
def test_window_of_a_folder(path: str, window_id: int, window: int) -> None:
    """From the home window the path decides."""
    candidate = candidate_from_item(make_item(path, folder=True), window_id)

    assert candidate is not None
    assert candidate.command.startswith(f"ActivateWindow({window},")


def test_name_and_images_are_taken_from_the_item() -> None:
    """Wrapped images are decoded and video thumbnails are dropped."""
    item = make_item("smb://a/b.mkv", label="  ")
    item.art = {"thumb": "image://video@smb%3a%2f%2fa%2fb.mkv/", "icon": "image://http%3a%2f%2fh%2fa.jpg/"}
    item.art["fanart"] = "special://home/f.jpg"

    candidate = candidate_from_item(item, HOME)

    assert candidate is not None
    assert candidate.name == "smb://a/b.mkv"
    assert (candidate.icon, candidate.fanart) == ("http://h/a.jpg", "special://home/f.jpg")

    item.setProperty("favourites.image", "http://h/poster.jpg")
    with_image = candidate_from_item(item, HOME)
    assert with_image is not None
    assert with_image.icon == "http://h/poster.jpg"


def commands() -> list[str]:
    """Return the commands stored in the root."""
    return [item.command for item in library_store().load().children(ROOT_ID)]


def test_add_and_add_again(kodi: FakeKodi) -> None:
    """The second addition only reports it."""
    kodi.choices.extend([0, 0])
    item = make_item("smb://a/b.mkv")

    add_from_context(item, HOME)
    add_from_context(item, HOME)

    assert commands() == ['PlayMedia("smb://a/b.mkv")']
    assert kodi.notifications == ['Added to "Favourites Manager"', 'Already in "Favourites Manager"']


def test_add_cancelled_adds_nothing(kodi: FakeKodi) -> None:
    """Closing the folder list."""
    kodi.choices.append(-1)

    add_from_context(make_item("smb://a/b.mkv"), HOME)

    assert commands() == []
    assert kodi.notifications == []


def test_item_that_cannot_be_added_is_notified(kodi: FakeKodi) -> None:
    """No folder is asked."""
    add_from_context(make_item(""), HOME)

    assert kodi.notifications == ["This item cannot be added to the favourites"]
    assert kodi.shown_choices == []
