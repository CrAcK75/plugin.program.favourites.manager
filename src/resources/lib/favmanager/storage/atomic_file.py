"""Whole-file reads and atomic writes that tolerate the short locks of Windows and of the antivirus."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, TypeVar

ATTEMPTS = 40
RETRY_SECONDS = 0.05

T = TypeVar("T")


def _retry(action: Callable[[], T]) -> T:
    """Run an action again while another program keeps the file open.

    Args:
        action: The file operation.

    Returns:
        The result of the action.

    Raises:
        PermissionError: If the file is still in use after the last attempt.
    """
    for _ in range(ATTEMPTS - 1):
        try:
            return action()
        except PermissionError:
            time.sleep(RETRY_SECONDS)
    return action()


def read_bytes(path: Path) -> bytes:
    """Read a whole file.

    Args:
        path: The file.

    Returns:
        Its content.

    Raises:
        OSError: If the file is missing or cannot be read.
    """
    return _retry(path.read_bytes)


def write_bytes(path: Path, data: bytes) -> None:
    """Replace a file in one step: a reader sees the old content or the new one, never a part of it.

    Args:
        path: The file; its folder must exist.
        data: The new content.

    Raises:
        OSError: If the file cannot be written; the old content is still in place.
    """
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _retry(lambda: os.replace(temporary, path))
