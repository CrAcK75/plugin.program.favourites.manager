"""Tests of the connection test of the settings."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import connection_test
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.kodi.vfs_folder import VfsFolder
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings


def run() -> None:
    """Call the view."""
    connection_test.check_connection(Request("/backup/test"))


def test_folder_that_works(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """No file is left behind."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    run()

    assert kodi.notifications == ["The connection works"]
    assert list(vfs.root.iterdir()) == []


def test_read_only_folder(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """A backup would fail."""
    kodi.remote = RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer(""))
    vfs.writable = False
    with pytest.raises(AddonError) as caught:
        run()

    assert caught.value.code is ErrorCode.REMOTE_REFUSED


@pytest.mark.parametrize("answer", [True, False])
def test_plain_ftp_proposes_ftps(kodi: FakeKodi, vfs: FakeVfs, monkeypatch: pytest.MonkeyPatch, answer: bool) -> None:
    """The setting changes only when FTPS works."""
    opened: list[RemoteSettings] = []

    @contextmanager
    def open_remote(settings: RemoteSettings) -> Iterator[VfsFolder]:
        opened.append(settings)
        yield VfsFolder(vfs.url)

    monkeypatch.setattr(connection_test, "open_remote", open_remote)
    kodi.remote = RemoteSettings(RemoteKind.FTP, "", FtpServer("host"))
    kodi.confirms.append(answer)
    run()

    kind = RemoteKind.FTPS if answer else RemoteKind.FTP
    assert (opened[0].kind, opened[0].server.secure, kodi.remote.kind) == (kind, answer, kind)
    assert kodi.notifications == ["The connection works: FTPS is now in use" if answer else "The connection works"]


def test_ftps_that_fails_keeps_the_setting(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """The user can run the test again and stay on FTP."""

    def refuse(settings: RemoteSettings) -> None:
        raise AddonError(ErrorCode.REMOTE_NO_TLS)

    monkeypatch.setattr(connection_test, "open_remote", refuse)
    kodi.remote = RemoteSettings(RemoteKind.FTP, "", FtpServer("host"))
    kodi.confirms.append(True)
    with pytest.raises(AddonError):
        run()

    assert kodi.remote.kind is RemoteKind.FTP
