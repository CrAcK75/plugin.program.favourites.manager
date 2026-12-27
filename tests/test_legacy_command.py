"""Tests of the commands written by Super Favourites."""

from __future__ import annotations

from urllib.parse import quote_plus

import pytest

from resources.lib.favmanager.formats.legacy_command import (
    LegacyCommand,
    legacy_folder_path,
    parse_legacy_command,
    points_to_legacy_addon,
)

OPTIONS = quote_plus("fanart=C:\\f a.jpg&desc={}&winID=10025".format(quote_plus("Più & meno")))
FOLDER = "special://profile/addon_data/x/Super Favourites/A b"
LEGACY_URL = "plugin://plugin.program.super.favourites/"


@pytest.mark.parametrize(
    ("command", "clean"),
    [
        ('PlayMedia("plugin://a/?x=1&sf_options=@_options_sf")', 'PlayMedia("plugin://a/?x=1")'),
        ('PlayMedia("plugin://a/?sf_options=@_options_sf")', 'PlayMedia("plugin://a/")'),
        ('PlayMedia("plugin://a/?sf_options=@_options_sf&x=1")', 'PlayMedia("plugin://a/?x=1")'),
        ('PlayMedia("plugin://a/?y=2&sf_options=@_options_sf&x=1")', 'PlayMedia("plugin://a/?y=2&x=1")'),
    ],
)
def test_parse_legacy_command_separates_the_options(command: str, clean: str):
    parsed = parse_legacy_command(command.replace("@", OPTIONS))

    assert parsed == LegacyCommand(clean, "C:\\f a.jpg", "Più & meno")


def test_parse_legacy_command_without_options_keeps_the_command():
    assert parse_legacy_command("Quit") == LegacyCommand("Quit")


def test_legacy_folder_path_reads_only_folder_links():
    folder_link = f'ActivateWindow(10025,"{LEGACY_URL}?label=x&mode=400&path={quote_plus(FOLDER)}",return)'
    search_link = f'ActivateWindow(10025,"{LEGACY_URL}?mode=0&keyword=x",return)'

    assert legacy_folder_path(folder_link) == FOLDER
    assert legacy_folder_path(search_link) == ""
    assert points_to_legacy_addon(search_link)
    assert not points_to_legacy_addon('PlayMedia("plugin://a/")')
