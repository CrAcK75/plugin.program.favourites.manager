"""Tests of the destination of the backups read from the settings and opened."""

from __future__ import annotations

import weakref
from collections.abc import Callable

import pytest
import xbmcaddon

from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, remote_access
from resources.lib.favmanager.kodi.remote_access import open_remote
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings


class FakeSettings:
    """Settings of the addon: as in Kodi, a change is lost when their ``Addon`` object does not exist any more."""

    def __init__(self) -> None:
        self.owner: Callable[[], xbmcaddon.Addon | None] = lambda: None
        self.values: dict[str, object] = {
            "remote_kind": 2,
            "remote_folder": "smb://nas/share/",
            "ftp_host": " ftp://nas.local/ ",
            "ftp_port": 2121,
            "sftp_port": 2222,
            "ftp_user": "me",
            "ftp_password": " secret ",
            "ftp_folder": "/backup",
            "ftps_verify": True,
        }

    def getInt(self, key: str) -> object:  # noqa: N802 - Kodi API
        return self.values[key]

    getString = getBool = getInt  # noqa: N815 - Kodi API

    def setInt(self, key: str, value: object) -> None:  # noqa: N802 - Kodi API
        if self.owner() is not None:
            self.values[key] = value

    setString = setInt  # noqa: N815 - Kodi API


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> FakeSettings:
    """Replace the settings of Kodi."""
    fake = FakeSettings()

    def get_settings(self: xbmcaddon.Addon) -> FakeSettings:
        fake.owner = weakref.ref(self)
        return fake

    monkeypatch.setattr(xbmcaddon.Addon, "getSettings", get_settings)
    return fake


def test_settings_are_read_and_the_kind_is_saved(settings: FakeSettings) -> None:
    """The address is cleaned, the password is not touched."""
    remote = addon.remote_settings()

    assert remote.kind is RemoteKind.FTPS
    assert remote.server == FtpServer("nas.local", 2121, "me", " secret ", "/backup", True, True)
    addon.save_remote_kind(RemoteKind.FTP)
    assert settings.values["remote_kind"] == 1
    assert not addon.remote_settings().server.secure


def test_sftp_has_its_own_port_and_the_folder_is_saved(settings: FakeSettings) -> None:
    """The usual ports are different."""
    settings.values["remote_kind"] = 3
    addon.save_server_folder("backups/tv")

    remote = addon.remote_settings()
    assert remote.kind is RemoteKind.SFTP
    assert (remote.server.port, remote.server.folder, remote.server.secure) == (2222, "backups/tv", False)


@pytest.mark.parametrize("kind", list(RemoteKind))
def test_destination_not_chosen(kind: RemoteKind) -> None:
    """Every kind needs its own value."""
    with pytest.raises(AddonError) as caught, open_remote(RemoteSettings(kind, "", FtpServer(""))):
        pass

    assert caught.value.code is ErrorCode.REMOTE_NOT_CONFIGURED


def test_open_remote_uses_the_folder_of_the_kind(vfs: FakeVfs, monkeypatch: pytest.MonkeyPatch) -> None:
    """The connection is closed at the end."""
    events: list[str] = []

    class FakeFtp:
        def __init__(self, server: FtpServer) -> None:
            events.append(server.host)

        def close(self) -> None:
            events.append("closed")

    monkeypatch.setattr(remote_access, "FtpFolder", FakeFtp)
    with open_remote(RemoteSettings(RemoteKind.FOLDER, vfs.url, FtpServer("host"))) as folder:
        assert folder.list_files() == []
    with open_remote(RemoteSettings(RemoteKind.FTP, vfs.url, FtpServer("host"))):
        assert events == ["host"]

    assert events == ["host", "closed"]
