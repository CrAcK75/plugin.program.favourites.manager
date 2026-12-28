"""Expected failures of the addon.

The pure layers raise ``AddonError`` with a code; only the user interface turns the code into a localized message.
"""

from __future__ import annotations

from enum import Enum


class ErrorCode(Enum):
    """Kinds of expected failure."""

    LIBRARY_BUSY = "library_busy"
    LIBRARY_UNREADABLE = "library_unreadable"
    LIBRARY_TOO_NEW = "library_too_new"
    ITEM_NOT_FOUND = "item_not_found"
    INVALID_MOVE = "invalid_move"
    IMAGE_UNREADABLE = "image_unreadable"
    KODI_FAVOURITES_UNREADABLE = "kodi_favourites_unreadable"
    REMOTE_NOT_CONFIGURED = "remote_not_configured"
    REMOTE_UNREACHABLE = "remote_unreachable"
    REMOTE_LOGIN = "remote_login"
    REMOTE_CERTIFICATE = "remote_certificate"
    REMOTE_NO_TLS = "remote_no_tls"
    REMOTE_NO_SFTP = "remote_no_sftp"
    REMOTE_ACCESS = "remote_access"
    REMOTE_READ_ONLY = "remote_read_only"
    REMOTE_REFUSED = "remote_refused"
    REMOTE_FILE_MISSING = "remote_file_missing"
    BACKUP_INVALID = "backup_invalid"
    BACKUP_NOT_SAVED = "backup_not_saved"
    SYNC_DAMAGED = "sync_damaged"
    SYNC_TOO_NEW = "sync_too_new"
    SYNC_BUSY = "sync_busy"


class AddonError(Exception):
    """An expected failure, identified by its code.

    Args:
        code: The kind of failure.
        detail: Technical detail for the log, never shown to the user.
    """

    def __init__(self, code: ErrorCode, detail: str = "") -> None:
        super().__init__(f"{code.value}: {detail}" if detail else code.value)
        self.code = code
        self.detail = detail
