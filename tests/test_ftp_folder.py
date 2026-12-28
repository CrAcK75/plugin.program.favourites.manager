"""Tests of the FTP and FTPS folder against a real server."""

from __future__ import annotations

import ftplib
import socket
import ssl
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from ftp_server import HOST, PASSWORD, USER, LocalFtpServer, make_certificate
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.remote.ftp_folder import _FOLDER_LINE, FtpFolder, FtpServer
from resources.lib.favmanager.remote.remote_folder import write_safely


@pytest.fixture(scope="session")
def certificate(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return the certificate of the FTPS server."""
    return make_certificate(tmp_path_factory.mktemp("tls") / "server.pem")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Return the empty home of the user of the server."""
    folder = tmp_path / "home"
    folder.mkdir()
    return folder


@pytest.fixture(params=["ftp", "ftps"])
def server(request: pytest.FixtureRequest, home: Path, certificate: Path) -> Iterator[FtpServer]:
    """Run each test with FTP and with FTPS."""
    secure = request.param == "ftps"
    with LocalFtpServer(home, certificate if secure else None) as running:
        yield FtpServer(HOST, running.port, USER, PASSWORD, "/backups/tv", secure, verify_certificate=False)


def assert_error(code: ErrorCode, action) -> AddonError:
    """Check that an action fails with a code and never tells the password."""
    with pytest.raises(AddonError) as caught:
        action()
    assert caught.value.code is code
    assert PASSWORD not in str(caught.value)
    return caught.value


def test_every_operation(server: FtpServer, home: Path) -> None:
    """The folder is created, then files are written, listed, read, renamed and deleted."""
    data = bytes(range(256)) * 2000
    folder = FtpFolder(server)
    try:
        assert folder.list_files() == []
        write_safely(folder, "a.zip", data)
        assert folder.list_files() == ["a.zip"]
        assert (home / "backups" / "tv" / "a.zip").read_bytes() == data
        assert folder.read("a.zip") == data
        write_safely(folder, "a.zip", b"new")
        folder.rename("a.zip", "b.zip")
        assert folder.read("b.zip") == b"new"
        folder.delete("b.zip")
        assert folder.list_files() == []
    finally:
        folder.close()


def test_missing_file_is_told_apart(server: FtpServer) -> None:
    """Reading, deleting and renaming a file that does not exist."""
    folder = FtpFolder(server)
    try:
        assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.read("x"))
        assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.delete("x"))
        assert_error(ErrorCode.REMOTE_FILE_MISSING, lambda: folder.rename("x", "y"))
    finally:
        folder.close()


def test_folder_relative_to_the_home(server: FtpServer, home: Path) -> None:
    """A folder without the first slash starts from the home; an existing one is used as it is."""
    (home / "one").mkdir()
    folder = FtpFolder(replace(server, folder="one/two"))
    folder.write("a", b"1")
    folder.close()

    assert (home / "one" / "two" / "a").read_bytes() == b"1"


def test_wrong_password(server: FtpServer) -> None:
    """The detail has only the code of the answer."""
    error = assert_error(ErrorCode.REMOTE_LOGIN, lambda: FtpFolder(replace(server, password="wrong")))

    assert error.detail == "530"


def test_rename_on_a_server_that_does_not_replace_files(home: Path) -> None:
    """The old file is deleted first."""
    with LocalFtpServer(home, replaces_files=False) as running:
        folder = FtpFolder(FtpServer(HOST, running.port, USER, PASSWORD))
        folder.write("a", b"old")
        write_safely(folder, "a", b"new")

        assert folder.read("a") == b"new"
        assert folder.list_files() == ["a"]
        folder.close()


def test_ftps_on_a_server_without_tls(home: Path) -> None:
    """The password is never sent."""
    with LocalFtpServer(home) as running:
        server = FtpServer(HOST, running.port, USER, PASSWORD, secure=True)
        assert_error(ErrorCode.REMOTE_NO_TLS, lambda: FtpFolder(server))


def test_untrusted_certificate(home: Path, certificate: Path) -> None:
    """A self-signed certificate is refused when the check is on."""
    with LocalFtpServer(home, certificate) as running:
        server = FtpServer(HOST, running.port, USER, PASSWORD, secure=True)
        assert_error(ErrorCode.REMOTE_CERTIFICATE, lambda: FtpFolder(server))


def test_trusted_certificate(home: Path, certificate: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A known certificate passes the check, for the data connections too."""
    create = ssl.create_default_context
    monkeypatch.setattr(ssl, "create_default_context", lambda: create(cafile=str(certificate)))
    with LocalFtpServer(home, certificate) as running:
        folder = FtpFolder(FtpServer(HOST, running.port, USER, PASSWORD, secure=True))
        folder.write("a", b"1")
        assert folder.read("a") == b"1"
        folder.close()


def test_data_connections_resume_the_tls_session(home: Path, certificate: Path) -> None:
    """Servers such as vsftpd and FileZilla refuse the data connections with a new session."""
    with LocalFtpServer(home, certificate) as running:
        folder = FtpFolder(FtpServer(HOST, running.port, USER, PASSWORD, secure=True, verify_certificate=False))
        folder.list_files()
        connection = folder._ftp.transfercmd("NLST")
        assert isinstance(connection, ssl.SSLSocket)
        assert connection.session_reused
        connection.close()
        folder.close()


def test_unreachable_server() -> None:
    """Nobody listens on the port."""
    with socket.socket() as free:
        free.bind((HOST, 0))
        port = free.getsockname()[1]

    assert_error(ErrorCode.REMOTE_UNREACHABLE, lambda: FtpFolder(FtpServer(HOST, port), timeout=0.5))


def test_password_is_not_in_the_text_of_the_server() -> None:
    """The settings can be printed by mistake."""
    assert PASSWORD not in repr(FtpServer(HOST, password=PASSWORD))


@pytest.mark.parametrize("old_server", [True, False])
def test_folders_are_listed_and_never_created(
    server: FtpServer, home: Path, monkeypatch: pytest.MonkeyPatch, old_server: bool
) -> None:
    """An old server does not know the command made for programs."""
    (home / "backups" / "Living room").mkdir(parents=True)
    (home / "backups" / "file").write_bytes(b"")
    if old_server:

        def refuse(self: ftplib.FTP) -> None:
            raise ftplib.error_perm("500 Unknown command")

        monkeypatch.setattr(ftplib.FTP, "mlsd", refuse)
    folder = FtpFolder(replace(server, folder=""))
    try:
        assert folder.list_folders("") == ["backups"]
        assert folder.list_folders("backups") == ["Living room"]
        assert folder.list_folders("/") == ["backups"]
        assert_error(ErrorCode.REMOTE_REFUSED, lambda: folder.list_folders("nope"))
    finally:
        folder.close()
    assert [entry.name for entry in home.iterdir()] == ["backups"]


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("drwxr-xr-x   2 ftp      ftp          4096 Dec 27 18:26 Living room", "Living room"),
        ("drwxr-xr-x+  2 1000 1000 4096 Jan  1  2025 a", "a"),
        ("12-27-26  06:26PM       <DIR>          Living room", "Living room"),
        ("-rw-r--r--   1 ftp      ftp            10 Dec 27 18:26 file", ""),
        ("12-27-26  06:26PM                   10 file", ""),
        ("total 8", ""),
    ],
)
def test_lines_of_the_old_servers(line: str, name: str) -> None:
    """In the form of Unix and of DOS."""
    match = _FOLDER_LINE.match(line)

    assert (match.group(1) if match else "") == name
