"""The folder of the backups chosen in the settings."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from dataclasses import replace

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi.sftp_folder import list_sftp_folders, open_sftp_folder
from resources.lib.favmanager.kodi.vfs_folder import VfsFolder
from resources.lib.favmanager.remote.ftp_folder import FtpFolder
from resources.lib.favmanager.remote.remote_folder import RemoteFolder
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings


@contextlib.contextmanager
def open_remote(settings: RemoteSettings) -> Iterator[RemoteFolder]:
    """Open the destination of the backups for the duration of the ``with`` block.

    Args:
        settings: The destination.

    Raises:
        AddonError: ``REMOTE_NOT_CONFIGURED`` if it has not been chosen, or the failure of the connection.
    """
    if not settings.is_configured:
        raise AddonError(ErrorCode.REMOTE_NOT_CONFIGURED)
    with contextlib.closing(_open(settings)) as folder:
        yield folder


def list_server_folders(settings: RemoteSettings, path: str) -> list[str]:
    """Return the names of the folders inside a folder of the server, in alphabetical order.

    Args:
        settings: The destination, of a kind that uses a server.
        path: The folder, empty for that of the user.

    Raises:
        AddonError: The failure of the connection, ``REMOTE_REFUSED`` when the folder does not exist.
    """
    if settings.kind is RemoteKind.SFTP:
        names = list_sftp_folders(settings.server, path)
    else:
        with contextlib.closing(FtpFolder(replace(settings.server, folder=""))) as folder:
            names = folder.list_folders(path)
    return sorted((name for name in names if name.strip(".")), key=str.casefold)


def _open(settings: RemoteSettings) -> RemoteFolder:
    """Open the folder of a destination that has been chosen."""
    if settings.kind is RemoteKind.FOLDER:
        return VfsFolder(settings.folder)
    if settings.kind is RemoteKind.SFTP:
        return open_sftp_folder(settings.server)
    return FtpFolder(settings.server)
