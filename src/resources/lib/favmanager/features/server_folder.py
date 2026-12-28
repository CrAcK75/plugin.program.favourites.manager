"""Choice of the folder of the destination among those of the server."""

from __future__ import annotations

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import error_text
from resources.lib.favmanager.kodi.remote_access import list_server_folders
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.remote.remote_settings import RemoteSettings


def choose_server_folder(request: Request) -> None:
    """Connect to the server, let the user walk through its folders and save the chosen one in the settings.

    Kodi closes the settings to save what the user wrote: they are opened again at the end.
    """
    settings = addon.remote_settings()
    if not settings.is_configured:
        raise AddonError(ErrorCode.REMOTE_NOT_CONFIGURED)
    try:
        path = _walk(settings)
    except AddonError as error:
        # Without the addon for SFTP the user is asked to install it: another window would cover the question.
        if error.code is not ErrorCode.REMOTE_NO_SFTP:
            addon.open_backup_settings()
        raise
    if path is not None:
        addon.save_server_folder(path)
    addon.open_backup_settings()


def _walk(settings: RemoteSettings) -> str | None:
    """Show one folder after the other until the user chooses.

    Returns:
        The folder, empty for that of the user and without an initial slash inside it; None when cancelled.
    """
    path, folders = _first_folder(settings)
    while True:
        actions = [strings.USE_THIS_FOLDER, strings.NEW_FOLDER]
        if path != "/":
            actions.append(strings.PARENT_FOLDER)
        labels = [addon.get_string(action) for action in actions]
        index = dialogs.choose(path or addon.get_string(strings.USER_FOLDER), [*labels, *folders])
        if index < 0:
            return None
        if index >= len(actions):
            target = _join(path, folders[index - len(actions)])
        elif actions[index] == strings.USE_THIS_FOLDER:
            return path
        elif actions[index] == strings.NEW_FOLDER:
            name = dialogs.ask_text(addon.get_string(strings.FOLDER_NAME)).strip("/")
            if name:
                # The first backup, or the test of the connection, creates it.
                return _join(path, name)
            continue
        else:
            target = _parent(path)
        try:
            path, folders = target, _read(settings, target)
        except AddonError as error:
            if error.code is not ErrorCode.REMOTE_REFUSED:
                raise
            dialogs.notify(error_text(error), error=True)


def _first_folder(settings: RemoteSettings) -> tuple[str, list[str]]:
    """Return the folder of the settings, or that of the user when it does not exist, and what it contains."""
    folder = settings.server.folder
    path = folder.rstrip("/") or folder[:1]
    try:
        return path, _read(settings, path)
    except AddonError as error:
        if not path or error.code is not ErrorCode.REMOTE_REFUSED:
            raise
        return "", _read(settings, "")


def _read(settings: RemoteSettings, path: str) -> list[str]:
    """Read the folders of the server."""
    with dialogs.working(addon.get_string(strings.FOLDERS_RUNNING)):
        return list_server_folders(settings, path)


def _join(path: str, name: str) -> str:
    """Return the path of a folder inside another one."""
    return f"{path.rstrip('/')}/{name}" if path else name


def _parent(path: str) -> str:
    """Return the folder that contains another one; the root of the server is above the folder of the user."""
    if not path:
        return "/"
    above = path.rpartition("/")[0]
    return above or ("/" if path.startswith("/") else "")
