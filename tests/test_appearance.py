"""Tests of the change of appearance."""

from __future__ import annotations

from pathlib import Path

import pytest
import xbmcvfs

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features.appearance import change_appearance
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID, Item

ICON, BACKGROUND, COLOUR, DESCRIPTION = 0, 1, 2, 3


class LocalFile:
    """Stand-in of ``xbmcvfs.File`` on the local disk."""

    def __init__(self, path: str) -> None:
        self.path = Path(path)

    def readBytes(self) -> bytearray:  # noqa: N802 - Kodi API
        return bytearray(self.path.read_bytes())

    def __enter__(self) -> LocalFile:
        return self

    def __exit__(self, *args: object) -> None:
        pass


@pytest.fixture
def item_id(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> str:
    """Create a favourite and read files from the disk."""
    monkeypatch.setattr(xbmcvfs, "File", LocalFile)
    with library_store().edit() as library:
        return library.add_favourite(ROOT_ID, "a", "cmd").id


def change(kodi: FakeKodi, item_id: str, *choices: int) -> Item:
    """Run the view with some choices and return the stored item."""
    kodi.choices.extend(choices)
    change_appearance(Request("/x"), item_id)
    return library_store().load().get(item_id)


def test_icon_from_the_disk_is_copied_into_the_store(kodi: FakeKodi, item_id: str, tmp_path: Path) -> None:
    """The value is a reference of the copy."""
    source = tmp_path / "picture.PNG"
    source.write_bytes(b"data")
    kodi.paths.append(str(source))

    item = change(kodi, item_id, ICON)

    assert item.icon.startswith("image:")
    assert Path(image_store().resolve(item.icon)).read_bytes() == b"data"
    assert kodi.builtins == ["Container.Refresh"]


def test_shared_image_is_kept_as_it_is(kodi: FakeKodi, item_id: str) -> None:
    """Images of addons are present on every device."""
    kodi.paths.append("special://home/addons/x/icon.png")

    assert change(kodi, item_id, BACKGROUND).fanart == "special://home/addons/x/icon.png"


def test_empty_file_raises(kodi: FakeKodi, item_id: str, tmp_path: Path) -> None:
    """An empty image cannot be used."""
    source = tmp_path / "empty.png"
    source.write_bytes(b"")
    kodi.paths.append(str(source))

    with pytest.raises(AddonError) as caught:
        change(kodi, item_id, ICON)

    assert caught.value.code is ErrorCode.IMAGE_UNREADABLE


def test_colour_is_chosen_removed_and_validated(kodi: FakeKodi, item_id: str) -> None:
    """Only eight hexadecimal digits are accepted."""
    kodi.colours.extend(["ff112233", "red"])

    assert change(kodi, item_id, COLOUR).colour == "ff112233"
    assert change(kodi, item_id, COLOUR, 0).colour == "ff112233"
    assert change(kodi, item_id, COLOUR, 1).colour == ""
    assert kodi.builtins == ["Container.Refresh"] * 2


def test_description_is_saved(kodi: FakeKodi, item_id: str) -> None:
    """The typed text is stored."""
    kodi.texts.append("about")

    assert change(kodi, item_id, DESCRIPTION).description == "about"


@pytest.mark.parametrize("choices", [(-1,), (ICON,), (BACKGROUND,), (COLOUR,), (DESCRIPTION,)])
def test_cancel_at_any_level_changes_nothing(kodi: FakeKodi, item_id: str, choices: tuple[int, ...]) -> None:
    """No change and no refresh."""
    kodi.paths.append("")
    kodi.colours.append("")
    kodi.texts.append("")
    before = library_store().load().get(item_id)

    assert change(kodi, item_id, *choices) == before
    assert kodi.builtins == []


def test_cancel_of_the_action_on_a_value_keeps_it(kodi: FakeKodi, item_id: str) -> None:
    """Closing the choice between new value and removal keeps the value."""
    kodi.texts.append("about")
    change(kodi, item_id, DESCRIPTION)

    assert change(kodi, item_id, DESCRIPTION, -1).description == "about"
