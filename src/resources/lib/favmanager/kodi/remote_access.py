"""The folder of the backups chosen in the settings."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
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
    folder: RemoteFolder
    folder = VfsFolder(settings.folder) if settings.kind is RemoteKind.FOLDER else FtpFolder(settings.server)
    with contextlib.closing(folder):
        yield folder
