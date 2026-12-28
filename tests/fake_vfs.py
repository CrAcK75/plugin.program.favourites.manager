"""Stand-in of ``xbmcvfs`` on the local disk that fails like Kodi: with empty or false results, never exceptions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
import xbmcvfs


@dataclass
class FakeVfs:
    """Share ``smb://user:secret@nas/share/`` on a local folder. The flags prepare the failures."""

    root: Path
    url: str = "smb://user:secret@nas/share/"
    online: bool = True
    writable: bool = True
    lost_bytes: int = 0

    def path(self, url: str) -> Path:
        """Return the local path of a URL."""
        assert url.startswith(self.url), url
        return self.root / url[len(self.url) :]

    def exists(self, url: str) -> bool:
        return self.online and self.path(url).exists()

    def listdir(self, url: str) -> tuple[list[str], list[str]]:
        entries = list(self.path(url).iterdir()) if self.online else []
        return [entry.name for entry in entries if entry.is_dir()], [entry.name for entry in entries if entry.is_file()]

    def delete(self, url: str) -> bool:
        if self.online and self.writable:
            self.path(url).unlink()
            return True
        return False

    def mkdir(self, url: str) -> bool:
        """Create one folder, not its parents."""
        path = self.path(url)
        if not self.online or not self.writable or not path.parent.is_dir():
            return False
        path.mkdir()
        return True

    def rename(self, url: str, new_url: str) -> bool:
        """Refuse an existing destination, as Kodi does on Windows."""
        if not self.online or not self.writable or self.path(new_url).exists():
            return False
        self.path(url).rename(self.path(new_url))
        return True


class FakeFile:
    """Stand-in of ``xbmcvfs.File``."""

    def __init__(self, vfs: FakeVfs, url: str, mode: str = "r") -> None:
        self.vfs = vfs
        self.path = vfs.path(url)
        if mode == "w" and vfs.online and vfs.writable:
            self.path.write_bytes(b"")

    def __enter__(self) -> FakeFile:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def size(self) -> int:
        return self.path.stat().st_size if self.vfs.online and self.path.is_file() else 0

    def readBytes(self) -> bytearray:  # noqa: N802 - Kodi API
        data = self.path.read_bytes() if self.vfs.online and self.path.is_file() else b""
        return bytearray(data[: len(data) - self.vfs.lost_bytes])

    def write(self, data: bytearray) -> bool:
        if not self.vfs.online or not self.vfs.writable:
            return False
        self.path.write_bytes(bytes(data[: len(data) - self.vfs.lost_bytes]))
        return True


@pytest.fixture
def vfs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeVfs:
    """Replace ``xbmcvfs`` with a share on a temporary folder."""
    root = tmp_path / "share"
    root.mkdir()
    fake = FakeVfs(root)
    for name in ("exists", "listdir", "delete", "rename", "mkdir"):
        monkeypatch.setattr(xbmcvfs, name, getattr(fake, name))
    monkeypatch.setattr(xbmcvfs, "File", lambda url, mode="r": FakeFile(fake, url, mode))
    return fake
