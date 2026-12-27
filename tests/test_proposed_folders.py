"""Tests of the folders proposed by the addons."""

from __future__ import annotations

import json

import pytest

from resources.lib.favmanager.formats.proposed_folders import (
    MAX_FOLDERS,
    MAX_KEY,
    MAX_NAME,
    MAX_TEXT,
    ProposedFolder,
    parse_proposed_folders,
)
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.merge import merge
from resources.lib.favmanager.model.section import proposed_folder_id, section_id


def test_folders_keep_their_order_and_extra_fields_are_ignored() -> None:
    """The first one is the recommended one; spaces of the name are cleaned."""
    text = '[{"id": "one", "name": " First\\n  folder ", "icon": "x"}, {"id": "two", "name": "Città"}]'

    assert parse_proposed_folders(text) == (ProposedFolder("one", "First folder"), ProposedFolder("two", "Città"))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "no json",
        "{}",
        "null",
        "[]",
        '{"id": "one", "name": "First"}',
        "[" * MAX_TEXT,
        json.dumps([{"id": "one", "name": "First"}]) + " " * MAX_TEXT,
    ],
)
def test_text_that_is_not_a_list_or_is_too_long_gives_nothing(text: str) -> None:
    """No error reaches the user."""
    assert parse_proposed_folders(text) == ()


@pytest.mark.parametrize(
    "entry",
    [
        "one",
        None,
        {},
        {"id": "one"},
        {"name": "First"},
        {"id": 1, "name": "First"},
        {"id": "one", "name": ["First"]},
        {"id": "", "name": "First"},
        {"id": "one", "name": "  "},
        {"id": "o" * (MAX_KEY + 1), "name": "First"},
        {"id": "one", "name": "F" * (MAX_NAME + 1)},
        {"id": "\ud800", "name": "First"},
        {"id": "one", "name": "First\udfff"},
        {"id": "one", "name": "First\x00"},
    ],
)
def test_invalid_entries_are_skipped(entry: object) -> None:
    """The valid ones stay."""
    assert parse_proposed_folders(json.dumps([entry, {"id": "two", "name": "Second"}])) == (
        ProposedFolder("two", "Second"),
    )


def test_only_the_first_folders_are_read_and_the_first_of_a_repeated_id_wins() -> None:
    """A long list cannot fill the screen."""
    entries = [{"id": str(number), "name": f"Folder {number}"} for number in range(MAX_FOLDERS + 5)]
    repeated = [{"id": "one", "name": "First"}, {"id": "one", "name": "Second"}]

    assert len(parse_proposed_folders(json.dumps(entries))) == MAX_FOLDERS
    assert parse_proposed_folders(json.dumps(repeated)) == (ProposedFolder("one", "First"),)


def test_id_of_a_proposed_folder_never_changes() -> None:
    """The value is written in the libraries of the users."""
    section = section_id("plugin.video.example")

    assert proposed_folder_id(section, "blue") == "9af38b65-31d7-5198-aa32-1f214e03d0d0"
    assert proposed_folder_id(section, "blue") != proposed_folder_id(section_id("plugin.video.other"), "blue")


def test_two_devices_create_the_same_proposed_folder() -> None:
    """After the synchronization there is one folder with the favourites of both."""
    section = section_id("plugin.video.example")
    blue = proposed_folder_id(section, "blue")
    libraries = []
    for title in ("One", "Two"):
        library = Library()
        library.ensure_folder(section, "First")
        library.ensure_folder(blue, title, parent=section)
        library.add_favourite(blue, title, title)
        libraries.append(library)

    merged = Library(merge(None, libraries[0].items(), libraries[1].items()).items)

    assert [item.id for item in merged.folders()] == [section, blue]
    assert {item.name for item in merged.children(blue)} == {"One", "Two"}
