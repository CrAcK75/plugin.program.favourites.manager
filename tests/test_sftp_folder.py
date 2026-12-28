"""Tests of the folder of an SFTP server, with the Kodi addon for SFTP replaced by a local folder."""

from __future__ import annotations

import socket
from collections.abc import Callable
from dataclasses import replace

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import sftp_folder
from resources.lib.favmanager.kodi.remote_access import list_server_folders, open_remote
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_folder import write_safely
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings

SERVER = FtpServer("nas", 22, "me", "p@ss/1", "backups/tv")
URL = "sftp://me:p%40ss%2F1@nas:22/"


class FakeConnection:
    """Connection to a server that sends a greeting."""

    def __init__(self, greeting: bytes) -> None:
        self.greeting = greeting

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def recv(self, size: int) -> bytes:
        return self.greeting[:size]


def answer(monkeypatch: pytest.MonkeyPatch, greeting: bytes) -> None:
    """Prepare what the server sends to who connects."""
    monkeypatch.setattr(socket, "create_connection", lambda address, timeout: FakeConnection(greeting))


@pytest.fixture
def sftp(kodi: FakeKodi, vfs: FakeVfs, monkeypatch: pytest.MonkeyPatch) -> FakeVfs:
    """Return a server that works; ``~`` is the folder of the user."""
    kodi.addons[sftp_folder.SFTP_ADDON_ID] = ("SFTP support", "")
    vfs.url = URL
    (vfs.root / "~").mkdir()
    answer(monkeypatch, b"SSH-2.0-OpenSSH_9.6")
    return vfs


def failure(action: Callable[[], object]) -> ErrorCode:
    """Return the code of the failure of an action, which never tells the password."""
    with pytest.raises(AddonError) as caught:
        action()
    assert "p%40ss" not in str(caught.value) and SERVER.password not in str(caught.value)
    return caught.value.code


@pytest.mark.parametrize(("folder", "inside"), [("backups/tv", "~/backups/tv"), ("/srv/tv/", "srv/tv"), ("", "~")])
def test_missing_folder_is_created_and_used(sftp: FakeVfs, folder: str, inside: str) -> None:
    """A folder without an initial slash is inside that of the user."""
    with open_remote(RemoteSettings(RemoteKind.SFTP, "", replace(SERVER, folder=folder))) as remote:
        write_safely(remote, "a.json", b"data")

        assert remote.list_files() == ["a.json"]
        assert remote.read("a.json") == b"data"
    assert (sftp.root / inside / "a.json").read_bytes() == b"data"


def test_folder_is_never_listed_with_the_path_of_its_files(sftp: FakeVfs, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi would then not find the files."""
    listed: list[str] = []
    listdir = sftp.listdir
    monkeypatch.setattr("xbmcvfs.listdir", lambda url: listed.append(url) or listdir(url))
    settings = RemoteSettings(RemoteKind.SFTP, "", SERVER)
    with open_remote(settings) as remote:
        remote.list_files()
    list_server_folders(settings, "")

    assert listed == [f"{URL}~/backups/tv/./", f"{URL}~/./"]


def test_folder_that_cannot_be_created(sftp: FakeVfs) -> None:
    """The user has no right to write there."""
    sftp.writable = False

    assert failure(lambda: sftp_folder.open_sftp_folder(SERVER)) is ErrorCode.REMOTE_REFUSED


def test_folders_are_listed_in_order(sftp: FakeVfs) -> None:
    """Without the files, from the folder of the user, from one inside it or from the root."""
    for name in ("~/b", "~/A", "~/A/c", "srv"):
        (sftp.root / name).mkdir()
    (sftp.root / "~" / "file").write_bytes(b"")
    settings = RemoteSettings(RemoteKind.SFTP, "", SERVER)

    assert list_server_folders(settings, "") == ["A", "b"]
    assert list_server_folders(settings, "A") == ["c"]
    assert list_server_folders(settings, "/") == ["srv", "~"]
    assert failure(lambda: list_server_folders(settings, "nope")) is ErrorCode.REMOTE_REFUSED


def test_failures_are_told_apart(sftp: FakeVfs, kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi reports them all in the same way."""

    def attempt() -> ErrorCode:
        return failure(lambda: sftp_folder.open_sftp_folder(SERVER))

    sftp.online = False
    assert attempt() is ErrorCode.REMOTE_ACCESS
    answer(monkeypatch, b"220 FTP server")
    assert attempt() is ErrorCode.REMOTE_UNREACHABLE

    def refuse(address: object, timeout: float) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr(socket, "create_connection", refuse)
    assert attempt() is ErrorCode.REMOTE_UNREACHABLE
    kodi.addons.clear()
    assert attempt() is ErrorCode.REMOTE_NO_SFTP
