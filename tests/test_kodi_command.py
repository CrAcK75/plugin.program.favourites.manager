"""Tests of the parsing of the Kodi built-in commands."""

from __future__ import annotations

import pytest

from resources.lib.favmanager.formats import kodi_command


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            'ActivateWindow(10025,"plugin://x/?a=1,2&b=(c)",return)',
            ("ActivateWindow", ["10025", "plugin://x/?a=1,2&b=(c)", "return"]),
        ),
        (r'PlayMedia("C:\\a\\b \"q\", c.mkv")', ("PlayMedia", [r'C:\a\b "q", c.mkv'])),
        (r"PlayMedia(c:\videos\cool.avi)", ("PlayMedia", [r"c:\videos\cool.avi"])),
        ("RunScript(special://x/a b/run.py, f(1,2) )", ("RunScript", ["special://x/a b/run.py", "f(1,2)"])),
        ("ActivateWindow(home)", ("ActivateWindow", ["home"])),
        ("Quit", ("Quit", [])),
        ("Quit()", ("Quit", [])),
    ],
)
def test_split_command_returns_plain_parameters(command: str, expected: tuple[str, list[str]]):
    assert kodi_command.split_command(command) == expected


@pytest.mark.parametrize("value", ['a"b', "C:\\x\\", "a,b(c", '\\"', "è ü"])
def test_quote_survives_split_command(value: str):
    quoted = kodi_command.quote(value)

    assert kodi_command.split_command(f"PlayMedia({quoted})") == ("PlayMedia", [value])
    assert kodi_command.command_target(f"ActivateWindow(10025,{quoted},return)") == value


def test_command_target_without_path_is_empty():
    assert kodi_command.command_target("ActivateWindow(home)") == ""


def test_decode_favourites_url_returns_the_command():
    url = "favourites://PlayMedia(%22a%20b%2bc%22)/"

    assert kodi_command.decode_favourites_url(url) == 'PlayMedia("a b+c")'


@pytest.mark.parametrize(
    ("command", "addon_id"),
    [
        ('ActivateWindow(10025,"plugin://plugin.video.x/a/?b=c",return)', "plugin.video.x"),
        ('PlayMedia("plugin://plugin.audio.y?z=1")', "plugin.audio.y"),
        ("RunPlugin(plugin://plugin.program.z/)", "plugin.program.z"),
        ('RunAddon("plugin.video.x")', ""),
        ('PlayMedia("smb://a/plugin.mkv")', ""),
        ("RunPlugin(plugin:///x)", ""),
        ("ReloadSkin()", ""),
    ],
)
def test_command_addon(command: str, addon_id: str) -> None:
    """Only the plugin URLs have an addon."""
    assert kodi_command.command_addon(command) == addon_id
