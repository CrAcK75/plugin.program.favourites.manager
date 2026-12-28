"""Tests of the choice of the folder on the server."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from resources.lib.favmanager import main
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import server_folder
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings

USE = "Use this folder"
NEW = "New folder..."
UP = "Go up one level"
HOME = "Folder of the user"
SETTINGS = ["Addon.OpenSettings(plugin.program.favourites.manager)", "SetFocus(-199)"]
FOLDERS = {"": ["backups", "locked"], "backups": ["tv"], "backups/tv": [], "/": ["home", "srv"], "/srv": []}


@pytest.fixture
def saved(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the server, and return the folders saved in the settings."""
    result: list[str] = []

    def folders(settings: RemoteSettings, path: str) -> list[str]:
        if path not in FOLDERS:
            raise AddonError(ErrorCode.REMOTE_REFUSED)
        return FOLDERS[path]

    monkeypatch.setattr(server_folder, "list_server_folders", folders)
    monkeypatch.setattr(addon, "save_server_folder", result.append)
    use_folder(kodi, "")
    return result


def use_folder(kodi: FakeKodi, folder: str) -> None:
    """Set the folder written in the settings."""
    kodi.remote = RemoteSettings(RemoteKind.FTPS, "", FtpServer("host", folder=folder))


def run() -> None:
    """Run the command as the button of the settings does."""
    main.run(["plugin://plugin.program.favourites.manager/backup/folder", "-1", ""])


@pytest.mark.parametrize(
    ("start", "choices", "headings"),
    [
        ("", [USE], [HOME]),
        ("", ["backups", "tv", USE], [HOME, "backups", "backups/tv"]),
        ("backups/tv/", [UP, UP, UP, "srv", USE], ["backups/tv", "backups", HOME, "/", "/srv"]),
        ("/srv", [UP, USE], ["/srv", "/"]),
        ("gone", [USE], [HOME]),
    ],
)
def test_walk_through_the_folders(
    kodi: FakeKodi, saved: list[str], start: str, choices: list[str], headings: list[str]
) -> None:
    """It starts from the folder of the settings, or from that of the user when it does not exist."""
    use_folder(kodi, start)
    kodi.choices = list(choices)
    run()

    assert kodi.headings == headings
    assert saved == [headings[-1].replace(HOME, "")]
    assert kodi.builtins == SETTINGS
    assert kodi.notifications == []


def test_nothing_is_above_the_root(kodi: FakeKodi, saved: list[str]) -> None:
    """The entry to go up is missing there."""
    use_folder(kodi, "/")
    kodi.choices = [USE]
    run()

    assert kodi.shown_choices == [[USE, NEW, "home", "srv"]]


def test_new_folder(kodi: FakeKodi, saved: list[str]) -> None:
    """An empty name goes back to the list; the folder is created by who uses it."""
    kodi.choices = ["backups", NEW, NEW]
    kodi.texts = ["", "phone/"]
    run()

    assert saved == ["backups/phone"]


def test_cancel_changes_nothing(kodi: FakeKodi, saved: list[str]) -> None:
    """The settings are shown again."""
    kodi.choices = [-1]
    run()

    assert saved == []
    assert kodi.builtins == SETTINGS


def test_refused_folder_leaves_the_user_where_they_were(kodi: FakeKodi, saved: list[str]) -> None:
    """The other folders can still be chosen."""
    kodi.choices = ["locked", "backups", USE]
    run()

    assert kodi.notifications == ["The folder or the server refused the operation"]
    assert saved == ["backups"]


@pytest.mark.parametrize(
    ("code", "text"),
    [
        (ErrorCode.REMOTE_LOGIN, "Wrong user name or password"),
        (ErrorCode.REMOTE_UNREACHABLE, "The folder or the server cannot be reached"),
    ],
)
def test_failed_connection_is_told_before_any_list(
    kodi: FakeKodi, saved: list[str], monkeypatch: pytest.MonkeyPatch, code: ErrorCode, text: str
) -> None:
    """The user finds the settings open to correct them."""

    def fail(settings: RemoteSettings, path: str) -> list[str]:
        raise AddonError(code)

    monkeypatch.setattr(server_folder, "list_server_folders", fail)
    run()

    assert kodi.shown_choices == []
    assert kodi.notifications == [text]
    assert kodi.builtins == SETTINGS
