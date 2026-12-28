"""Folder of an FTP or FTPS (explicit TLS) server."""

from __future__ import annotations

import contextlib
import ftplib
import io
import re
import socket
import ssl
from collections.abc import Iterator
from dataclasses import dataclass, field

from resources.lib.favmanager.core.errors import AddonError, ErrorCode

TIMEOUT_SECONDS = 20.0
DEFAULT_PORT = 21
_FOLDER_LINE = re.compile(r"(?:d\S*(?:\s+\S+){7}|\d\S*\s+\S+\s+<DIR>)\s+(.+)")


@dataclass(frozen=True)
class FtpServer:
    """Address and credentials of a server. The password never appears in ``repr``."""

    host: str
    port: int = DEFAULT_PORT
    user: str = ""
    password: str = field(default="", repr=False)
    folder: str = ""
    secure: bool = False
    verify_certificate: bool = True


class _TolerantSocket(ssl.SSLSocket):
    """TLS socket for the servers that close the data connection without the final TLS message.

    The transfer is still checked: the server confirms it on the control connection.
    """

    def unwrap(self) -> socket.socket:
        """Close the TLS layer, accepting a server that has already closed the connection."""
        try:
            return super().unwrap()
        except OSError:
            return self


class _FtpTls(ftplib.FTP_TLS):
    """FTPS client whose data connections resume the TLS session of the control one, as many servers require."""

    def ntransfercmd(self, cmd: str, rest: int | str | None = None) -> tuple[socket.socket, int | None]:
        """Open a data connection.

        Args:
            cmd: The FTP command.
            rest: Offset of the transfer.

        Returns:
            The connection and the expected size, when the server tells it.
        """
        connection, size = ftplib.FTP.ntransfercmd(self, cmd, rest)  # type: ignore[arg-type]
        if self._prot_p:  # type: ignore[attr-defined]
            session = self.sock.session if isinstance(self.sock, ssl.SSLSocket) else None
            connection = self.context.wrap_socket(connection, server_hostname=self.host, session=session)
        return connection, size


@contextlib.contextmanager
def _translated() -> Iterator[None]:
    """Turn the failures of ``ftplib`` into ``AddonError``."""
    try:
        yield
    except ssl.SSLCertVerificationError as error:
        raise AddonError(ErrorCode.REMOTE_CERTIFICATE, error.verify_message) from error
    except ftplib.Error as error:
        raise AddonError(ErrorCode.REMOTE_REFUSED, str(error)) from error
    except (OSError, EOFError, UnicodeError) as error:
        raise AddonError(ErrorCode.REMOTE_UNREACHABLE, f"{type(error).__name__}: {error}") from error


class FtpFolder:
    """Folder of a server, created when missing. The connection is opened at once.

    Args:
        server: The server.
        timeout: Seconds to wait for each answer.

    Raises:
        AddonError: ``REMOTE_UNREACHABLE``, ``REMOTE_LOGIN``, ``REMOTE_CERTIFICATE``, ``REMOTE_NO_TLS`` or
            ``REMOTE_REFUSED``.
    """

    def __init__(self, server: FtpServer, timeout: float = TIMEOUT_SECONDS) -> None:
        self._ftp = _FtpTls(context=_context(server), timeout=timeout) if server.secure else ftplib.FTP(timeout=timeout)
        # Python 3.8 has no "encoding" argument.
        self._ftp.encoding = "utf-8"
        try:
            self._open(server)
        except AddonError:
            self.close()
            raise

    def list_files(self) -> list[str]:
        """Return the names of the files, and those of the folders on the servers that list them too."""
        try:
            with _translated():
                names = self._ftp.nlst()
        except AddonError as error:
            # Many servers answer 550 when the folder is empty.
            if error.code is ErrorCode.REMOTE_REFUSED and error.detail.startswith("550"):
                return []
            raise
        return [name for name in (entry.replace("\\", "/").rsplit("/", 1)[-1] for entry in names) if name.strip(".")]

    def list_folders(self, path: str) -> list[str]:
        """Return the names of the folders inside a folder, which becomes the current one.

        Args:
            path: The folder, empty for the current one.
        """
        with _translated():
            if path:
                self._ftp.cwd(path)
            try:
                return [name for name, facts in self._ftp.mlsd() if facts.get("type", "").lower() == "dir"]
            except ftplib.error_perm:
                # An old server: its list is a text for people, in the form of Unix or of DOS.
                lines: list[str] = []
                self._ftp.dir(lines.append)
        return [match.group(1) for match in map(_FOLDER_LINE.match, lines) if match]

    def read(self, name: str) -> bytes:
        """Return the content of a file."""
        chunks: list[bytes] = []
        with self._existing(name):
            self._ftp.retrbinary(f"RETR {name}", chunks.append)
        return b"".join(chunks)

    def write(self, name: str, data: bytes) -> None:
        """Create or overwrite a file."""
        with _translated():
            self._ftp.storbinary(f"STOR {name}", io.BytesIO(data))

    def delete(self, name: str) -> None:
        """Delete a file."""
        with self._existing(name):
            self._ftp.delete(name)

    def rename(self, name: str, new_name: str) -> None:
        """Rename a file, replacing the one that already has the new name."""
        try:
            with self._existing(name):
                self._ftp.rename(name, new_name)
        except AddonError as error:
            # Some servers do not replace a file.
            if error.code is not ErrorCode.REMOTE_REFUSED or new_name not in self.list_files():
                raise
            self.delete(new_name)
            with self._existing(name):
                self._ftp.rename(name, new_name)

    def close(self) -> None:
        """Close the connection."""
        with contextlib.suppress(ftplib.Error, OSError, EOFError, UnicodeError, AttributeError):
            self._ftp.quit()
        self._ftp.close()

    def _open(self, server: FtpServer) -> None:
        """Connect, log in and enter the folder."""
        with _translated():
            self._ftp.connect(server.host, server.port)
        if isinstance(self._ftp, ftplib.FTP_TLS):
            with _translated():
                try:
                    self._ftp.auth()
                except ftplib.Error as error:
                    raise AddonError(ErrorCode.REMOTE_NO_TLS, str(error)) from error
        with _translated():
            try:
                self._ftp.login(server.user, server.password)
            except ftplib.error_perm as error:
                # Only the code: some servers repeat the user name in the text.
                raise AddonError(ErrorCode.REMOTE_LOGIN, str(error)[:3]) from error
            if isinstance(self._ftp, ftplib.FTP_TLS):
                self._ftp.prot_p()
            if server.folder:
                self._enter(server.folder)

    def _enter(self, folder: str) -> None:
        """Make a folder the current one, creating it with its parents when missing."""
        try:
            self._ftp.cwd(folder)
        except ftplib.error_perm:
            if folder.startswith("/"):
                self._ftp.cwd("/")
            for part in filter(None, folder.split("/")):
                try:
                    self._ftp.cwd(part)
                except ftplib.error_perm:
                    self._ftp.mkd(part)
                    self._ftp.cwd(part)

    @contextlib.contextmanager
    def _existing(self, name: str) -> Iterator[None]:
        """Turn a refusal into ``REMOTE_FILE_MISSING`` when the file is not in the folder."""
        try:
            with _translated():
                yield
        except AddonError as error:
            if error.code is ErrorCode.REMOTE_REFUSED and name not in self.list_files():
                raise AddonError(ErrorCode.REMOTE_FILE_MISSING, name) from error
            raise


def _context(server: FtpServer) -> ssl.SSLContext:
    """Return the TLS settings: without the check of the certificate any server is accepted."""
    context = ssl.create_default_context()
    if not server.verify_certificate:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    context.sslsocket_class = _TolerantSocket
    return context
