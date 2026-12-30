"""Identity of the addon and access to its strings, settings, folders and log.

No other module uses ``xbmcaddon``, reads a setting or writes to the Kodi log.
"""

from __future__ import annotations

from pathlib import Path

import xbmc
import xbmcaddon
import xbmcvfs

from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings

ADDON_ID = "plugin.program.favourites.manager"
ADDON_NAME = "Favourites Manager"
BASE_URL = f"plugin://{ADDON_ID}"
PROFILE_URL = f"special://profile/addon_data/{ADDON_ID}/"
# Kodi numbers the categories of the settings window from -200 upwards: this is the second one.
BACKUP_CATEGORY_CONTROL = -199


def get_string(string_id: int) -> str:
    """Return a localized string.

    Args:
        string_id: One of the ids of ``kodi/strings.py``.

    Returns:
        The text in the language of Kodi.
    """
    return xbmcaddon.Addon(ADDON_ID).getLocalizedString(string_id)


def translate_path(path: str) -> str:
    """Return the path on the device of a ``special://`` path; any other path is returned unchanged.

    Args:
        path: The Kodi path.

    Returns:
        The path on the device.
    """
    return xbmcvfs.translatePath(path)


def install_dir() -> str:
    """Return the folder where the addon is installed."""
    return xbmcaddon.Addon(ADDON_ID).getAddonInfo("path")


def profile_dir() -> Path:
    """Return the data folder of the addon, created when missing."""
    folder = Path(translate_path(PROFILE_URL))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def show_commands() -> bool:
    """Tell whether the commands (new folder, Kodi favourites, settings) are shown at the end of the lists."""
    return xbmcaddon.Addon(ADDON_ID).getSettings().getBool("show_commands")


def window_enabled() -> bool:
    """Tell whether the addon opens with the full screen interface."""
    return xbmcaddon.Addon(ADDON_ID).getSettings().getBool("window_enabled")


def sync_enabled() -> bool:
    """Tell whether the favourites are synchronized by themselves with the other devices."""
    return xbmcaddon.Addon(ADDON_ID).getSettings().getBool("sync_enabled")


def installed_addon(addon_id: str) -> tuple[str, str] | None:
    """Return the name and the path of the icon of an addon, None when it is not installed or is disabled."""
    try:
        found = xbmcaddon.Addon(addon_id)
    except RuntimeError:
        return None
    return found.getAddonInfo("name") or addon_id, found.getAddonInfo("icon")


def device_name() -> str:
    """Return the name that the user gave to this device in Kodi."""
    return xbmc.getInfoLabel("System.FriendlyName")


def remote_settings() -> RemoteSettings:
    """Return where the backups and the shared favourites are kept.

    The result contains credentials: never write it to the log.
    """
    settings = xbmcaddon.Addon(ADDON_ID).getSettings()
    kind = RemoteKind(settings.getInt("remote_kind"))
    server = FtpServer(
        # A pasted address can start with "ftp://" and end with a slash.
        host=settings.getString("ftp_host").strip().split("://")[-1].strip("/"),
        port=settings.getInt("sftp_port" if kind is RemoteKind.SFTP else "ftp_port"),
        user=settings.getString("ftp_user").strip(),
        password=settings.getString("ftp_password"),
        folder=settings.getString("ftp_folder").strip(),
        secure=kind is RemoteKind.FTPS,
        verify_certificate=settings.getBool("ftps_verify"),
    )
    return RemoteSettings(kind, settings.getString("remote_folder"), server)


def save_remote_kind(kind: RemoteKind) -> None:
    """Change the kind of destination in the settings."""
    # Kodi saves only while the Addon object exists: without the variable the value is lost without an error.
    owner = xbmcaddon.Addon(ADDON_ID)
    owner.getSettings().setInt("remote_kind", int(kind))


def save_server_folder(folder: str) -> None:
    """Change the folder on the server in the settings."""
    # As in save_remote_kind, the variable keeps the Addon object alive until Kodi has saved.
    owner = xbmcaddon.Addon(ADDON_ID)
    owner.getSettings().setString("ftp_folder", folder)


def open_backup_settings() -> None:
    """Open the settings on the page of the backups, without waiting for the user to close them."""
    xbmc.executebuiltin(f"Addon.OpenSettings({ADDON_ID})")
    xbmc.executebuiltin(f"SetFocus({BACKUP_CATEGORY_CONTROL})")


def install_addon(addon_id: str) -> None:
    """Ask Kodi to install an addon; Kodi asks the user to confirm."""
    xbmc.executebuiltin(f"InstallAddon({addon_id})")


def open_settings() -> bool:
    """Open the settings window of the addon until the user closes it.

    Returns:
        True when the user has turned the full screen interface on.
    """
    was_enabled = window_enabled()
    xbmcaddon.Addon(ADDON_ID).openSettings()
    return window_enabled() and not was_enabled


def log(message: str, *args: object, level: int = xbmc.LOGINFO) -> None:
    """Write a line to the Kodi log.

    Args:
        message: Text with ``%s`` placeholders.
        args: Values of the placeholders.
        level: One of the ``xbmc.LOG*`` levels.
    """
    xbmc.log(f"[{ADDON_ID}] {message % args if args else message}", level)
