"""Restore of a backup, always after a local copy of the current favourites."""

from __future__ import annotations

from datetime import datetime

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import manage
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import error_text, image_store, library_store
from resources.lib.favmanager.kodi.remote_access import open_remote
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.storage.backup_archive import BackupArchive
from resources.lib.favmanager.storage.backup_name import BackupFile, parse_backups
from resources.lib.favmanager.storage.safety_copies import SafetyCopies

REPLACE = 0


def restore_backup(request: Request) -> None:
    """Ask for a backup and for how to use it, then restore it."""
    copies = SafetyCopies(addon.profile_dir())
    with dialogs.working(addon.get_string(strings.RESTORE_RUNNING)):
        remote, local = _remote_backups(bool(copies.list())), copies.list()
    if not remote and not local:
        dialogs.notify(addon.get_string(strings.NO_BACKUPS))
        return
    safety = addon.get_string(strings.SAFETY_COPY)
    labels = [f"{_moment(backup)} - {backup.device_name}" for backup in remote]
    labels += [safety.format(_moment(backup)) for backup in local]
    index = dialogs.choose(addon.get_string(strings.RESTORE), labels)
    if index < 0:
        return
    with dialogs.working(addon.get_string(strings.RESTORE_RUNNING)):
        if index < len(remote):
            with open_remote(addon.remote_settings()) as folder:
                data = folder.read(remote[index].name)
        else:
            data = copies.read(local[index - len(remote)])
        archive = BackupArchive(data)
    content = Library(archive.items).descendants(ROOT_ID)
    folders = sum(item.is_folder for item in content)
    heading = addon.get_string(strings.RESTORE_MODE).format(folders, len(content) - folders)
    mode = dialogs.choose(heading, [addon.get_string(strings.REPLACE_ALL), addon.get_string(strings.ADD_MISSING)])
    if mode < 0:
        return
    text = _apply(archive, mode == REPLACE, copies)
    addon.log("Backup restored, %s", "replacing everything" if mode == REPLACE else "adding what was missing")
    dialogs.notify(text)
    manage.refresh()


def _remote_backups(has_local: bool) -> list[BackupFile]:
    """Return the backups of the destination, newest first.

    Args:
        has_local: True when there are safety copies: a failure is then shown without stopping the restore, and a
            destination that has not been chosen is not a failure.
    """
    settings = addon.remote_settings()
    if has_local and not settings.is_configured:
        return []
    try:
        with open_remote(settings) as folder:
            return parse_backups(folder.list_files())
    except AddonError as error:
        if not has_local:
            raise
        addon.log("Backups not listed: %s", error, level=xbmc.LOGWARNING)
        dialogs.notify(error_text(error), error=True)
        return []


def _apply(archive: BackupArchive, replace_all: bool, copies: SafetyCopies) -> str:
    """Save the safety copy and change the library.

    Args:
        archive: The checked backup.
        replace_all: True to replace everything, False to add only what is missing.
        copies: The safety copies.

    Returns:
        The text that tells the result.

    Raises:
        AddonError: If anything fails; the library is then unchanged.
    """
    images = image_store()
    try:
        with library_store().edit(recover=True) as library:
            copies.save(library, images, datetime.now())
            for data, extension in archive.images():
                images.add(data, extension)
            if not replace_all:
                return addon.get_string(strings.ITEMS_ADDED).format(library.add_missing(archive.items))
            library.replace_all(archive.items)
            return addon.get_string(strings.RESTORE_DONE)
    except OSError as error:
        raise AddonError(ErrorCode.BACKUP_NOT_SAVED, str(error)) from error


def _moment(backup: BackupFile) -> str:
    """Return the date and time of a backup, for the list."""
    return backup.moment.strftime("%Y-%m-%d %H:%M")
