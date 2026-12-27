"""Backups of the library: on request, or once a day when Kodi starts or the addon is used."""

from __future__ import annotations

from datetime import datetime

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import error_text, image_store, library_store
from resources.lib.favmanager.kodi.listing import menu_command
from resources.lib.favmanager.kodi.remote_access import open_remote
from resources.lib.favmanager.kodi.router import Request, url_for
from resources.lib.favmanager.remote.remote_folder import RemoteFolder, write_safely
from resources.lib.favmanager.storage.backup_archive import create_backup
from resources.lib.favmanager.storage.backup_name import (
    abandoned_partials,
    backup_name,
    exists_for_day,
    outdated,
    parse_backups,
)
from resources.lib.favmanager.storage.backup_state import BackupState
from resources.lib.favmanager.storage.file_lock import exclusive_lock

KEPT_BACKUPS = 5
LOCK_FILE = "backup.lock"


def backup_now(request: Request) -> None:
    """Make a backup, even when the one of today already exists."""
    state = BackupState(addon.profile_dir())
    now = datetime.now()
    with dialogs.working(addon.get_string(strings.BACKUP_RUNNING)), open_remote(addon.remote_settings()) as remote:
        _save_backup(remote, state, now)
    dialogs.notify(addon.get_string(strings.BACKUP_DONE))


def start_daily_backup() -> None:
    """Start the daily backup in another script when it is due, so the current one never waits for it."""
    if addon.remote_settings().is_configured and BackupState(addon.profile_dir()).is_due(datetime.now()):
        xbmc.executebuiltin(menu_command(url_for("/backup/daily")))


def daily_backup(request: Request) -> None:
    """Make the backup of today unless this device already has one. Only the first failure of the day is shown."""
    folder = addon.profile_dir()
    try:
        with exclusive_lock(folder / LOCK_FILE, timeout=0):
            _daily_backup(BackupState(folder), datetime.now())
    except TimeoutError:
        addon.log("The daily backup is already running")
    except OSError as error:
        addon.log("The daily backup cannot start: %s", error, level=xbmc.LOGWARNING)


def _daily_backup(state: BackupState, now: datetime) -> None:
    """Make the backup of today if it is due, recording how it went."""
    settings = addon.remote_settings()
    if not settings.is_configured or not state.is_due(now):
        return
    state.record_attempt(now)
    try:
        if len(library_store().load().items()) == 1:
            addon.log("No favourites yet: the daily backup is skipped")
            return
        with open_remote(settings) as remote:
            if exists_for_day(parse_backups(remote.list_files()), state.device_id(), now.date()):
                state.record_done(now)
            else:
                _save_backup(remote, state, now)
    except AddonError as error:
        addon.log("Daily backup: %s", error, level=xbmc.LOGWARNING)
        if state.record_failure(now):
            dialogs.notify(error_text(error), error=True)


def _save_backup(remote: RemoteFolder, state: BackupState, now: datetime) -> None:
    """Write a backup, then delete the oldest ones and the incomplete ones of this device.

    Raises:
        AddonError: If the backup cannot be made; a failure of the cleaning is only logged.
    """
    try:
        device_id = state.device_id()
        name = backup_name(addon.device_name(), device_id, now)
        write_safely(remote, name, create_backup(library_store().load(), image_store()))
        state.record_done(now)
    except OSError as error:
        raise AddonError(ErrorCode.BACKUP_NOT_SAVED, str(error)) from error
    addon.log("Backup saved: %s", name)
    try:
        names = remote.list_files()
        old = [backup.name for backup in outdated(parse_backups(names), device_id, KEPT_BACKUPS)]
        for unwanted in [*old, *abandoned_partials(names, device_id, now)]:
            remote.delete(unwanted)
    except AddonError as error:
        addon.log("Old backups not deleted: %s", error, level=xbmc.LOGWARNING)
