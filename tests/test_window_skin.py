"""Tests of the skin file of the full screen interface: controls, arrows, images, texts and resolution."""

from __future__ import annotations

import itertools
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from resources.lib.favmanager.kodi import addon, windows
from resources.lib.favmanager.window import library_window
from resources.lib.favmanager.window.library_window import ENTRIES_PANEL, ROWS_LIST, SEARCH_BUTTON, SETTINGS_BUTTON
from test_addon_files import SOURCE_DIR, string_ids

SKINS_DIR = SOURCE_DIR / "resources" / "skins"
WINDOW_FILE: Path = SKINS_DIR / windows.SKIN / windows.SKIN_RESOLUTION / library_window.WINDOW_FILE
ROOT = ET.parse(WINDOW_FILE).getroot()
CONTROLS = {int(control.get("id", 0)): control for control in ROOT.iter("control") if control.get("id")}
HAS_ENTRIES = f"Integer.IsGreater(Container({ENTRIES_PANEL}).NumItems,0)"
SELECTABLE = {SEARCH_BUTTON, SETTINGS_BUTTON, ROWS_LIST, ENTRIES_PANEL}


def reached(start: int, has_entries: bool) -> set[int]:
    """Return the ids of the controls that the arrows reach from one of them."""
    found, to_visit = set(), [start]
    while to_visit:
        control = to_visit.pop()
        if control in found:
            continue
        found.add(control)
        for move in itertools.chain.from_iterable(CONTROLS[control].findall(name) for name in ("onleft", "onright", "onup", "ondown")):
            condition = move.get("condition", "")
            assert condition.lstrip("!") in ("", HAS_ENTRIES)
            if (move.text or "").isdigit() and (not condition or has_entries != condition.startswith("!")):
                to_visit.append(int(move.text or 0))
    return found


def test_there_is_a_single_resolution() -> None:
    """With two of them Kodi only looks in the one closest to the screen, and a window that is not there does not open."""
    folders = {skin.name: {item.name for item in skin.iterdir()} for skin in SKINS_DIR.iterdir()}

    assert folders == {windows.SKIN: {windows.SKIN_RESOLUTION, "media"}}


@pytest.mark.parametrize("has_entries", [True, False])
def test_every_control_is_reached_with_the_arrows(has_entries: bool) -> None:
    """Kodi does not select a list without rows, nor the scrollbars."""
    expected = SELECTABLE if has_entries else SELECTABLE - {ENTRIES_PANEL}

    for start in expected:
        assert reached(start, has_entries) == expected


def test_arrows_find_a_control_when_none_is_selected() -> None:
    """A click on an empty place takes the selection away: without a default control the keys would do nothing."""
    assert int(ROOT.findtext("defaultcontrol", "0")) == ROWS_LIST


def test_lists_show_whole_rows() -> None:
    """The last row is never cut, and the panel has four columns."""
    for list_id, columns in ((ROWS_LIST, 1), (ENTRIES_PANEL, 4)):
        control = CONTROLS[list_id]
        for layout in (control.find("itemlayout"), control.find("focusedlayout")):
            assert layout is not None
            assert divmod(int(control.findtext("width", "0")), int(layout.get("width", "1"))) == (columns, 0)
            assert int(control.findtext("height", "0")) % int(layout.get("height", "1")) == 0


def test_images_exist() -> None:
    """Those written in the file; the others are given by the addon."""
    names = {node.text or "" for node in ROOT.iter() if node.tag.startswith("texture")}
    images = {name for name in names if not name.startswith("$INFO")}

    assert images == {image.name for image in (SKINS_DIR / windows.SKIN / "media").iterdir()}


def test_texts_are_strings_of_the_addon() -> None:
    """No text is written in the file."""
    labels = {node.text or "" for node in ROOT.iter("label")}
    ids = {int(number) for number in re.findall(rf"\$ADDON\[{re.escape(addon.ADDON_ID)} (\d+)\]", " ".join(labels))}

    assert all(label.startswith(("$INFO[", "$ADDON[")) for label in labels)
    assert ids
    assert ids <= string_ids()


def test_properties_are_those_written_by_the_window() -> None:
    """A property with another name would show nothing."""
    text = WINDOW_FILE.read_text(encoding="utf-8")
    written = {value for name, value in vars(library_window).items() if name.endswith("_PROPERTY")}

    assert set(re.findall(r"Property\((\w+)\)", text)) == written - {library_window.ROW_PROPERTY}
