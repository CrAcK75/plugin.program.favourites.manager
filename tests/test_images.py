"""Tests of the images of the titles."""

from __future__ import annotations

import pytest

from resources.lib.favmanager.kodi.images import is_poster


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("https://h/addons/poster.jpg", True),
        ("smb://nas/film/poster.jpg", True),
        ("C:\\Kodi\\userdata\\addon_data\\plugin.program.favourites.manager\\images\\a.png", True),
        ("special://home/addons/plugin.video.x/resources/images/movie.png", False),
        ("C:\\Kodi\\addons\\plugin.video.x\\resources\\images\\list.png", False),
        ("resource://resource.images.x/a.png", False),
        ("special://skin/media/a.png", False),
        ("DefaultVideo.png", False),
        ("", False),
    ],
)
def test_icons_are_not_posters(path: str, expected: bool) -> None:
    """The images of Kodi, of the skins and of the addons are icons."""
    assert is_poster(path) is expected
