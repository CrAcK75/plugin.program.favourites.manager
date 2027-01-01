"""Synchronization of the favourites with the other devices: on request, or by itself while Kodi is running."""

from __future__ import annotations

import xbmc

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import manage
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import error_text, image_store, library_store
from resources.lib.favmanager.kodi.remote_access import open_remote
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.remote.synchronizer import LocalFiles, Outcome, Synchronizer
from resources.lib.favmanager.storage.file_lock import exclusive_lock

LOCK_FILE = "sync.lock"
# How long a request of the user waits for the automatic synchronization to end.
LOCK_WAIT_SECONDS = 30.0
INTERVAL_SECONDS = 15 * 60.0
# Several changes in a row are sent together.
QUIET_SECONDS = 10.0
_PLAYING = "Player.HasMedia"
_OWN_PAGE = f"String.StartsWith(Container.FolderPath,{addon.BASE_URL})"


def sync_now(request: Request) -> None:
    """Synchronize on request, also when the automatic synchronization is off."""
    with dialogs.working(addon.get_string(strings.SYNC_RUNNING)):
        outcome = _synchronize(LOCK_WAIT_SECONDS)
    dialogs.notify(_losses_text(outcome) or addon.get_string(strings.SYNC_DONE))
    _refresh_own_page(outcome)


def bring_up_to_date() -> bool:
    """Synchronize before a change that the user did not ask for, when the automatic synchronization is on.

    Returns:
        False when the synchronization failed: the library may be old. The failure is only logged.
    """
    if not _is_automatic():
        return True
    try:
        outcome = _synchronize(LOCK_WAIT_SECONDS)
    except AddonError as error:
        addon.log("Synchronization before a change: %s", error, level=xbmc.LOGWARNING)
        return False
    losses = _losses_text(outcome)
    if losses:
        dialogs.notify(losses)
    _refresh_own_page(outcome)
    return True


class AutomaticSync:
    """Synchronizes at the start of Kodi, soon after a change on this device, and from time to time.

    What it has to tell waits for the end of the playback. A failure is told once, until a synchronization succeeds.

    Args:
        now: The current time in seconds, from any clock that never goes back.
    """

    def __init__(self, now: float) -> None:
        self._next = now
        self._fingerprint = library_store().fingerprint()
        self._failed = False
        self._message = ""

    def step(self, now: float, settings_changed: bool) -> None:
        """Do what is due. It is called every few seconds, and an expected failure never leaves it.

        Args:
            now: The current time, from the clock of the constructor.
            settings_changed: True when the user changed the settings after the last call.
        """
        fingerprint = library_store().fingerprint()
        if fingerprint != self._fingerprint:
            self._fingerprint = fingerprint
            self._next = now + QUIET_SECONDS
        if settings_changed:
            self._failed = False
            self._next = now
        if now >= self._next:
            self._next = now + INTERVAL_SECONDS
            if _is_automatic():
                self._run()
        if self._message and not xbmc.getCondVisibility(_PLAYING):
            dialogs.notify(self._message, error=self._failed)
            self._message = ""

    def _run(self) -> None:
        """Synchronize once and prepare what to tell."""
        try:
            outcome = _synchronize(0)
        except AddonError as error:
            addon.log("Automatic synchronization: %s", error, level=xbmc.LOGWARNING)
            if error.code is not ErrorCode.SYNC_BUSY and not self._failed:
                self._failed = True
                self._message = error_text(error)
            return
        # A failure that is still waiting for the end of the playback is no longer true.
        pending = "" if self._failed else self._message
        self._failed = False
        self._message = _losses_text(outcome) or pending
        _refresh_own_page(outcome)


def _is_automatic() -> bool:
    """Tell whether the user turned on the automatic synchronization and chose its destination."""
    return addon.sync_enabled() and addon.remote_settings().is_configured


def _synchronize(lock_seconds: float) -> Outcome:
    """Synchronize the library, one script at a time.

    Args:
        lock_seconds: How long to wait for a synchronization that is already running.

    Raises:
        AddonError: If the synchronization fails, ``SYNC_BUSY`` if the other one does not end in time.
    """
    folder = addon.profile_dir()
    try:
        with exclusive_lock(folder / LOCK_FILE, lock_seconds), open_remote(addon.remote_settings()) as remote:
            return Synchronizer(LocalFiles(folder, library_store(), image_store()), remote, addon.log).run()
    except TimeoutError as error:
        raise AddonError(ErrorCode.SYNC_BUSY, str(error)) from error
    except OSError as error:
        raise AddonError(ErrorCode.BACKUP_NOT_SAVED, str(error)) from error


def _losses_text(outcome: Outcome) -> str:
    """Return what to tell when another device deleted many items, empty otherwise."""
    return addon.get_string(strings.SYNC_ITEMS_GONE).format(outcome.losses.count) if outcome.losses.are_many else ""


def _refresh_own_page(outcome: Outcome) -> None:
    """Show the changes that arrived, only when the page on the screen belongs to this addon."""
    if outcome.changed and xbmc.getCondVisibility(_OWN_PAGE):
        manage.refresh()
