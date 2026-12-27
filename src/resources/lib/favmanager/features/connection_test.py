"""Test of the destination of the backups."""

from __future__ import annotations

import uuid
from dataclasses import replace

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.remote_access import open_remote
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.remote.remote_folder import write_safely
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings


def check_connection(request: Request) -> None:
    """Write, read and delete a small file; with plain FTP propose FTPS first."""
    settings = addon.remote_settings()
    message = strings.CONNECTION_OK
    plain = settings.kind is RemoteKind.FTP and settings.is_configured
    if plain and dialogs.confirm(addon.get_string(strings.PREFER_FTPS)):
        settings = replace(settings, kind=RemoteKind.FTPS, server=replace(settings.server, secure=True))
        message = strings.FTPS_ENABLED
    with dialogs.working(addon.get_string(strings.CONNECTION_RUNNING)):
        _try_operations(settings)
    if message == strings.FTPS_ENABLED:
        addon.save_remote_kind(RemoteKind.FTPS)
    dialogs.notify(addon.get_string(message))


def _try_operations(settings: RemoteSettings) -> None:
    """Try every operation that a backup needs.

    Raises:
        AddonError: If one fails.
    """
    # Two devices can test the same folder at the same time.
    name = f"favourites-manager-test-{uuid.uuid4().hex[:8]}.txt"
    content = name.encode("ascii")
    with open_remote(settings) as folder:
        write_safely(folder, name, content)
        try:
            if name not in folder.list_files() or folder.read(name) != content:
                raise AddonError(ErrorCode.REMOTE_REFUSED, "the test file is different")
        finally:
            folder.delete(name)
