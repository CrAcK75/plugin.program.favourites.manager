"""Table of the routes and the only place that shows the expected failures."""

from __future__ import annotations

import time
from typing import Callable

import xbmc
import xbmcgui
import xbmcplugin

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import (
    appearance,
    backup,
    browse,
    connection_test,
    image_folder,
    kodi_page,
    manage,
    open_item,
    restore,
    sections,
    server_folder,
    sync,
    trash,
    visibility,
)
from resources.lib.favmanager.features.add_item import add_from_context
from resources.lib.favmanager.kodi import addon, dialogs, strings, windows
from resources.lib.favmanager.kodi.library_access import error_text
from resources.lib.favmanager.kodi.router import NO_HANDLE, Request, Router, parse_request, url_for
from resources.lib.favmanager.kodi.sftp_folder import SFTP_ADDON_ID
from resources.lib.favmanager.window import launcher
from resources.lib.favmanager.window.library_window import Commands

SERVICE_DELAY_SECONDS = 30.0
SERVICE_STEP_SECONDS = 5.0


def build_router() -> Router:
    """Return the router with every route of the addon."""
    router = Router()
    router.add("/", show_main_page)
    router.add("/window", open_window)
    router.add("/folder/<item_id>", browse.show_folder)
    router.add("/open/<item_id>", open_item.open_favourite)
    router.add("/addon/<addon_id>", sections.show_section)
    router.add("/image-folder", image_folder.update_image_folder)
    router.add("/settings", browse.show_settings)
    router.add("/new/<item_id>", manage.new_folder)
    router.add("/rename/<item_id>", manage.rename)
    router.add("/move/<item_id>", manage.move)
    router.add("/copy/<item_id>", manage.copy)
    router.add("/up/<item_id>", manage.move_up)
    router.add("/down/<item_id>", manage.move_down)
    router.add("/position/<item_id>", manage.change_position)
    router.add("/sort/<item_id>", manage.change_sort)
    router.add("/content/<item_id>", manage.change_content)
    router.add("/hide/<item_id>", visibility.hide)
    router.add("/choose/<item_id>", visibility.choose_shown)
    router.add("/delete/<item_id>", manage.delete)
    router.add("/delete-many/<item_id>", manage.delete_many)
    router.add("/trash", trash.show_trash)
    router.add("/trash/open/<item_id>", trash.open_trashed)
    router.add("/trash/restore", trash.restore_many)
    router.add("/trash/restore/<item_id>", trash.restore)
    router.add("/trash/purge/<item_id>", trash.purge)
    router.add("/trash/empty", trash.empty)
    router.add("/appearance/<item_id>", appearance.change_appearance)
    router.add("/kodi", kodi_page.show_kodi_favourites)
    router.add("/kodi/open", kodi_page.open_kodi_favourite)
    router.add("/kodi/copy", kodi_page.copy_kodi_favourite)
    router.add("/kodi/move", kodi_page.move_kodi_favourite)
    router.add("/backup", backup.backup_now)
    router.add("/backup/daily", backup.daily_backup)
    router.add("/backup/test", connection_test.check_connection)
    router.add("/backup/folder", server_folder.choose_server_folder)
    router.add("/restore", restore.restore_backup)
    router.add("/sync", sync.sync_now)
    return router


def show_main_page(request: Request) -> None:
    """Show the main folder and, when the user is entering the addon and has turned it on, the full screen interface.

    A widget or another addon that reads this page always gets its entries, and nothing else.
    """
    browse.show_root(request)
    if addon.window_enabled() and windows.wait_until_shown(url_for("/")):
        open_window(request)


def open_window(request: Request) -> None:
    """Open the full screen interface, whatever its setting is."""
    launcher.open_window(Commands(run_url, guarded))


def run_url(url: str) -> None:
    """Run a command of the addon in this script, showing its expected failure.

    Args:
        url: The URL of the command, one of those built by ``url_for``.
    """
    path, _, query = url.partition("?")
    request = parse_request([path, str(NO_HANDLE), query])
    guarded(lambda: _dispatch(request))


def _dispatch(request: Request) -> None:
    """Serve a request whose route exists."""
    build_router().dispatch(request)


def guarded(action: Callable[[], None]) -> bool:
    """Run an action, showing its expected failure.

    Args:
        action: What to run.

    Returns:
        False if the action failed.
    """
    try:
        action()
    except AddonError as error:
        _show_failure(error)
        return False
    return True


def _show_failure(error: AddonError) -> None:
    """Tell an expected failure; when something is only missing, propose to add it instead."""
    if error.code is ErrorCode.REMOTE_NOT_CONFIGURED:
        if dialogs.confirm(addon.get_string(strings.ASK_OPEN_SETTINGS)):
            addon.open_backup_settings()
    elif error.code is ErrorCode.REMOTE_NO_SFTP:
        if dialogs.confirm(addon.get_string(strings.ASK_INSTALL_SFTP)):
            addon.install_addon(SFTP_ADDON_ID)
    else:
        addon.log("%s", error, level=xbmc.LOGWARNING)
        dialogs.notify(error_text(error), error=True)


def run(arguments: list[str]) -> None:
    """Serve one invocation of the plugin.

    Args:
        arguments: ``sys.argv``.
    """
    request = parse_request(arguments)
    matched: list[bool] = []
    succeeded = guarded(lambda: matched.append(build_router().dispatch(request)))
    if succeeded and not matched[0]:
        addon.log("Unknown route %s", request.path)
        succeeded = False
    if not succeeded and request.handle != NO_HANDLE:
        xbmcplugin.endOfDirectory(request.handle, succeeded=False)
    if not request.path.startswith(("/backup", "/restore")):
        backup.start_daily_backup()


def run_context(item: xbmcgui.ListItem, window_id: int) -> None:
    """Serve the context menu item of Kodi.

    Args:
        item: The chosen item.
        window_id: Id of the window that shows it.
    """
    guarded(lambda: add_from_context(item, window_id))
    backup.start_daily_backup()


class SettingsMonitor(xbmc.Monitor):
    """Tells when Kodi closes and when the user changes the settings of the addon."""

    def __init__(self) -> None:
        super().__init__()
        self._changed = False

    def onSettingsChanged(self) -> None:  # noqa: N802 - Kodi API
        """Remember that the settings changed. Kodi calls it during ``waitForAbort``."""
        self._changed = True

    def take_changed(self) -> bool:
        """Tell whether the settings changed after the last call."""
        changed, self._changed = self._changed, False
        return changed


def run_service() -> None:
    """Clean up and make the daily backup when Kodi starts, then synchronize until it closes.

    Everything waits until the network had time to connect.
    """
    monitor = SettingsMonitor()
    if monitor.waitForAbort(SERVICE_DELAY_SECONDS):
        return
    trash.purge_expired()
    trash.delete_unused_images()
    backup.start_daily_backup()
    automatic = sync.AutomaticSync(time.monotonic())
    while True:
        automatic.step(time.monotonic(), monitor.take_changed())
        if monitor.waitForAbort(SERVICE_STEP_SECONDS):
            return
