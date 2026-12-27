"""Tests of the import page on real folders."""

from __future__ import annotations

from pathlib import Path

import pytest
import xbmcvfs

from conftest import FakeKodi
from resources.lib.favmanager.features.legacy_page import DEFAULT_ROOT, import_legacy
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID


class LocalFile:
    """Stand-in of ``xbmcvfs.File`` on the local disk; a missing file reads as empty."""

    def __init__(self, path: str) -> None:
        self.path = Path(addon.translate_path(path))

    def readBytes(self) -> bytearray:  # noqa: N802 - Kodi API
        return bytearray(self.path.read_bytes() if self.path.is_file() else b"")

    def __enter__(self) -> LocalFile:
        return self

    def __exit__(self, *args: object) -> None:
        pass


@pytest.fixture(autouse=True)
def disk(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ``xbmcvfs`` work on the local disk."""

    def exists(path: str) -> bool:
        return Path(addon.translate_path(path)).exists()

    def listdir(path: str) -> tuple[list[str], list[str]]:
        entries = list(Path(addon.translate_path(path)).iterdir())
        return [e.name for e in entries if e.is_dir()], [e.name for e in entries if e.is_file()]

    monkeypatch.setattr(xbmcvfs, "exists", exists)
    monkeypatch.setattr(xbmcvfs, "listdir", listdir)
    monkeypatch.setattr(xbmcvfs, "File", LocalFile)


def make_data(root: Path, config: str = "") -> Path:
    """Create a folder with one favourite and one entry that cannot be imported."""
    folder = root / "Films"
    folder.mkdir(parents=True)
    (folder / "folder.cfg").write_text(config, encoding="utf-8")
    search = 'ActivateWindow(10001,"plugin://plugin.program.super.favourites/?mode=0",return)'
    (folder / "favourites.xml").write_text(
        f'<favourites><favourite name="a">PlayMedia(x)</favourite>'
        f'<favourite name="s">{search}</favourite></favourites>',
        encoding="utf-8",
    )
    return root


def default_data(kodi: FakeKodi, config: str = "") -> Path:
    """Create the data in the default folder of the profile."""
    return make_data(Path(DEFAULT_ROOT.replace("special://profile", kodi.profile.as_posix())), config)


def snapshot(root: Path) -> dict[str, bytes]:
    """Return the content of every file."""
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def stored() -> list[str]:
    """Return the names of the items but the root."""
    return sorted(item.name for item in library_store().load().items() if item.id != ROOT_ID)


def run() -> None:
    """Call the view."""
    import_legacy(Request("/import"))


def test_import_from_the_default_folder(kodi: FakeKodi) -> None:
    """Items are added, the others listed and the old files unchanged."""
    root = default_data(kodi)
    before = snapshot(root)
    kodi.choices.append(0)
    kodi.confirms.append(True)

    run()

    assert stored() == ["Films", "a"]
    assert kodi.questions == ["Folders found: 1, favourites found: 1. The old data is not changed. Import them?"]
    assert kodi.notifications == ["Folders added: 1, favourites added: 1"]
    assert kodi.shown_texts == ["Films/s"]
    assert kodi.builtins == ["Container.Refresh"]
    assert snapshot(root) == before


def test_import_from_another_folder(kodi: FakeKodi, tmp_path: Path) -> None:
    """Without the default folder the user chooses one."""
    kodi.paths.append(str(make_data(tmp_path / "other")))
    kodi.confirms.append(True)

    run()

    assert stored() == ["Films", "a"]


@pytest.mark.parametrize(("config", "confirms"), [("", [False]), ("LOCK=x", [True, False])])
def test_refusal_changes_nothing(kodi: FakeKodi, config: str, confirms: list[bool]) -> None:
    """Both questions can stop the import."""
    default_data(kodi, config)
    kodi.choices.append(0)
    kodi.confirms.extend(confirms)

    run()

    assert stored() == []
    assert kodi.builtins == []
    assert len(kodi.questions) == len(confirms)


def test_empty_folder_is_reported(kodi: FakeKodi, tmp_path: Path) -> None:
    """Nothing to import."""
    empty = tmp_path / "empty"
    empty.mkdir()
    kodi.paths.append(str(empty))

    run()

    assert kodi.notifications == ["No favourites found in this folder"]
    assert kodi.questions == []
