"""Where the backups are kept, as chosen in the settings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from resources.lib.favmanager.remote.ftp_folder import FtpServer


class RemoteKind(IntEnum):
    """Kinds of destination, with the values of the ``remote_kind`` setting."""

    FOLDER = 0
    FTP = 1
    FTPS = 2
    SFTP = 3


@dataclass(frozen=True)
class RemoteSettings:
    """The destination: ``folder`` is a Kodi path used by ``FOLDER``, ``server`` is used by the others.

    A Kodi path can contain credentials: never write it to the log.
    """

    kind: RemoteKind
    folder: str
    server: FtpServer

    @property
    def is_configured(self) -> bool:
        """Tell whether the destination has been chosen."""
        return bool(self.folder if self.kind is RemoteKind.FOLDER else self.server.host)
