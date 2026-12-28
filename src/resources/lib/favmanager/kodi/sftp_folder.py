"""Folder of an SFTP server, reached through the Kodi addon that supports SFTP: Python has no SSH client."""

from __future__ import annotations

import socket
from urllib.parse import quote

import xbmcvfs

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.vfs_folder import VfsFolder
from resources.lib.favmanager.remote.ftp_folder import FtpServer

SFTP_ADDON_ID = "vfs.sftp"
TIMEOUT_SECONDS = 10.0
_GREETING = b"SSH-"
# After listing a folder Kodi looks for its files in that list, where it does not find those of an SFTP server whose
# password contains some symbols. The same folder with another name is not the one of the files.
_LISTING_SUFFIX = "./"


def open_sftp_folder(server: FtpServer) -> VfsFolder:
    """Open the folder of a server, creating it when missing.

    Args:
        server: The server. A folder without an initial slash is inside the folder of the user.

    Raises:
        AddonError: ``REMOTE_NO_SFTP``, ``REMOTE_UNREACHABLE``, ``REMOTE_ACCESS`` or ``REMOTE_REFUSED``.
    """
    _check_access(server)
    url = _url(server, server.folder)
    if not xbmcvfs.exists(url):
        _create(server)
    return VfsFolder(url, _LISTING_SUFFIX)


def list_sftp_folders(server: FtpServer, path: str) -> list[str]:
    """Return the names of the folders inside a folder of a server.

    Args:
        server: The server; its own folder is ignored.
        path: The folder, empty for that of the user.

    Raises:
        AddonError: As ``open_sftp_folder``; ``REMOTE_REFUSED`` when the folder does not exist.
    """
    _check_access(server)
    url = _url(server, path)
    if not xbmcvfs.exists(url):
        raise AddonError(ErrorCode.REMOTE_REFUSED, "folder not available")
    folders, _ = xbmcvfs.listdir(url + _LISTING_SUFFIX)
    return list(folders)


def _check_access(server: FtpServer) -> None:
    """Tell apart the failures that Kodi reports in the same way.

    The first connection only checks that an SSH server answers. Kodi would remember a failed one for a while.
    """
    if not addon.installed_addon(SFTP_ADDON_ID):
        raise AddonError(ErrorCode.REMOTE_NO_SFTP)
    try:
        with socket.create_connection((server.host, server.port), TIMEOUT_SECONDS) as connection:
            greeting = connection.recv(len(_GREETING))
    except (OSError, UnicodeError) as error:
        raise AddonError(ErrorCode.REMOTE_UNREACHABLE, f"{type(error).__name__}: {error}") from error
    if greeting != _GREETING:
        raise AddonError(ErrorCode.REMOTE_UNREACHABLE, "not an SSH server")
    if not xbmcvfs.exists(_url(server, "")) and not xbmcvfs.exists(_url(server, "/")):
        raise AddonError(ErrorCode.REMOTE_ACCESS)


def _create(server: FtpServer) -> None:
    """Create the folder of the server with its parents.

    One at a time: ``xbmcvfs.mkdirs`` does not support SFTP and writes the password to the Kodi log.
    """
    path = "/" if server.folder.startswith("/") else ""
    for part in filter(None, server.folder.split("/")):
        path += f"{part}/"
        url = _url(server, path)
        if not xbmcvfs.exists(url) and not xbmcvfs.mkdir(url):
            raise AddonError(ErrorCode.REMOTE_REFUSED, "cannot create the folder")


def _url(server: FtpServer, path: str) -> str:
    """Return the Kodi path of a folder, which contains the credentials: never write it to the log."""
    folder = path.strip("/")
    inside = folder if path.startswith("/") else f"~/{folder}"
    user = f"{quote(server.user, safe='')}:{quote(server.password, safe='')}"
    return f"sftp://{user}@{server.host}:{server.port}/{inside}".rstrip("/") + "/"
