"""Tests of the content of a page."""

from __future__ import annotations

import pytest

from resources.lib.favmanager.model.item import ContentMode, Item, Kind, MediaKind
from resources.lib.favmanager.model.page_content import page_content, shown_media

FOLDER = Item("folder", Kind.FOLDER)
FILM = Item("film", Kind.FAVOURITE, media=MediaKind.MOVIE)
SERIES = Item("series", Kind.FAVOURITE, media=MediaKind.SERIES)
OTHER = Item("other", Kind.FAVOURITE)


@pytest.mark.parametrize(
    ("shown", "content"),
    [
        ([], ContentMode.AUTO),
        ([FILM, FILM], ContentMode.MOVIES),
        ([SERIES], ContentMode.SERIES),
        ([FILM, SERIES], ContentMode.MIXED),
        ([FILM, OTHER], ContentMode.AUTO),
        ([FILM, FOLDER], ContentMode.AUTO),
    ],
)
def test_automatic_content_follows_what_is_shown(shown: list[Item], content: ContentMode) -> None:
    """Anything that is not a film nor a series, a subfolder included, leaves a plain list."""
    assert page_content(FOLDER, shown) is content


def test_choice_of_the_user_wins() -> None:
    """Whatever the folder contains."""
    chosen = Item("folder", Kind.FOLDER, content=ContentMode.SERIES)

    assert page_content(chosen, [FILM, FOLDER]) is ContentMode.SERIES


def test_only_the_favourites_without_a_kind_take_that_of_the_page() -> None:
    """The kind read when a favourite was added is kept, and a folder is never a title."""
    assert [shown_media(item, ContentMode.MOVIES) for item in (OTHER, SERIES, FOLDER)] == [MediaKind.MOVIE, MediaKind.SERIES, MediaKind.OTHER]
    assert shown_media(OTHER, ContentMode.MIXED) is MediaKind.OTHER
