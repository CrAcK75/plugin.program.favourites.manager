"""Tests of the reading and removal of the Kodi favourites."""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pytest
import xbmc

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.formats.kodi_command import command_target
from resources.lib.favmanager.kodi.kodi_favourites import (
    KodiFavourite,
    find_favourite,
    parse_favourites,
    read_favourites,
    remove_favourite,
)


def favourites_file(kodi: FakeKodi) -> Path:
    """Return the favourites file of the fake profile."""
    return kodi.profile / "favourites.xml"


def write(kodi: FakeKodi, *entries: tuple[str, str]) -> None:
    """Write favourites of (name, command)."""
    body = "".join(f"<favourite name={quoteattr(name)}>{escape(command)}</favourite>" for name, command in entries)
    favourites_file(kodi).write_text(f"<favourites>{body}</favourites>", encoding="utf-8")


def fake_json_rpc(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch, hidden: str = "") -> list[str]:
    """Apply the switch of Kodi to the file; a hidden target is not found and gets added."""
    calls: list[str] = []

    def execute(request: str) -> str:
        params = json.loads(request)["params"]
        path = params["path"]
        calls.append(path)
        entries = [(entry.name, entry.command) for entry in read_favourites()]
        added = f"PlayMedia({path})"
        if any(command == added for _, command in entries):
            entries = [entry for entry in entries if entry[1] != added]
        elif path != hidden and any(command_target(command) == path for _, command in entries):
            entries = [entry for entry in entries if command_target(entry[1]) != path]
        else:
            entries.append((params["title"], added))
        write(kodi, *entries)
        return "{}"

    monkeypatch.setattr(xbmc, "executeJSONRPC", execute)
    return calls


def test_parse_reads_entities_and_skips_incomplete_entries() -> None:
    """Only entries with name and command are kept."""
    data = b'<favourites><favourite name="A &amp; B" thumb="t.png">PlayMedia(&quot;x&quot;)</favourite><favourite name="">c</favourite><favourite name="empty"> </favourite></favourites>'

    assert parse_favourites(data) == [KodiFavourite("A & B", 'PlayMedia("x")', "t.png")]


@pytest.mark.parametrize("data", [b"<favourites>", b"<other/>"])
def test_parse_of_invalid_content_raises(data: bytes) -> None:
    """Broken files are reported."""
    with pytest.raises(AddonError) as caught:
        parse_favourites(data)

    assert caught.value.code is ErrorCode.KODI_FAVOURITES_UNREADABLE


def test_read_without_file_returns_nothing(kodi: FakeKodi) -> None:
    """A profile without favourites."""
    assert read_favourites() == []
    with pytest.raises(AddonError) as caught:
        find_favourite("x")
    with pytest.raises(AddonError) as raised:
        find_favourite("PlayMedia(http://user:secret@server)")
    assert "secret" not in str(raised.value)
    assert caught.value.code is ErrorCode.ITEM_NOT_FOUND


@pytest.mark.parametrize(
    "command",
    ['PlayMedia("smb://a/b.mkv")', 'ActivateWindow(10025,"plugin://x/",return)', "RunAddon(script.x)"],
)
def test_remove_switches_the_entry_off(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch, command: str) -> None:
    """One call removes the entry."""
    write(kodi, ("a", command), ("b", "PlayMedia(other)"))
    calls = fake_json_rpc(kodi, monkeypatch)

    assert remove_favourite(command) is True
    assert [entry.name for entry in read_favourites()] == ["b"]
    assert len(calls) == 1


def test_remove_with_two_entries_of_the_same_target_does_not_call_kodi(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi could remove the wrong one."""
    write(kodi, ("a", 'PlayMedia("x")'), ("b", "ShowPicture(x)"))
    calls = fake_json_rpc(kodi, monkeypatch)

    assert remove_favourite('PlayMedia("x")') is False
    assert calls == []


def test_remove_of_an_entry_kodi_does_not_find_undoes_the_addition(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second call takes the new entry away."""
    write(kodi, ("a", 'PlayMedia("x")'))
    calls = fake_json_rpc(kodi, monkeypatch, hidden="x")

    assert remove_favourite('PlayMedia("x")') is False
    assert len(calls) == 2
    assert [entry.command for entry in read_favourites()] == ['PlayMedia("x")']
