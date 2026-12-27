"""Tests of the page of the Kodi favourites."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlsplit

import pytest

from conftest import FakeKodi
from resources.lib.favmanager.features import kodi_page
from resources.lib.favmanager.kodi import icons
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID

COMMAND = 'PlayMedia("a&b+c è")'


@pytest.fixture
def favourites(kodi: FakeKodi) -> None:
    """Write one Kodi favourite."""
    (kodi.profile / "favourites.xml").write_text(
        '<favourites><favourite name="Film">PlayMedia(&quot;a&amp;b+c è&quot;)</favourite></favourites>',
        encoding="utf-8",
    )


def request() -> Request:
    """Create a request with the command of the favourite."""
    return Request("/kodi/copy", 1, {"command": COMMAND})


def stored() -> list[str]:
    """Return the commands stored in the root."""
    return [item.command for item in library_store().load().children(ROOT_ID)]


def test_list_shows_the_entries_with_their_menu(kodi: FakeKodi, favourites: None) -> None:
    """The command survives the URL of the menu."""
    kodi_page.show_kodi_favourites(Request("/kodi", 1))

    entry = kodi.entries[0]
    assert (entry.item.label, entry.is_folder) == ("Film", False)
    assert entry.item.art["icon"] == icons.FAVOURITE
    assert [label for label, _ in entry.item.menu] == ["Copy to Favourites Manager...", "Move to Favourites Manager..."]
    for url in [entry.url, *(command[len("RunPlugin(") : -1] for _, command in entry.item.menu)]:
        assert dict(parse_qsl(urlsplit(url).query)) == {"command": COMMAND}


def test_open_runs_the_command(kodi: FakeKodi) -> None:
    """The command of the URL is executed."""
    kodi_page.open_kodi_favourite(Request("/kodi/open", -1, {"command": COMMAND}))

    assert kodi.builtins == [COMMAND]


def fake_remove(monkeypatch: pytest.MonkeyPatch, result: bool) -> list[str]:
    """Replace the removal from Kodi and record its calls."""
    calls: list[str] = []

    def remove(command: str) -> bool:
        calls.append(command)
        return result

    monkeypatch.setattr(kodi_page, "remove_favourite", remove)
    return calls


def test_copy_leaves_the_entry_in_kodi(kodi: FakeKodi, favourites: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Copy never removes."""
    calls = fake_remove(monkeypatch, True)
    kodi.choices.append(0)

    kodi_page.copy_kodi_favourite(request())

    assert stored() == [COMMAND]
    assert calls == []


def test_copy_of_a_page_of_an_addon_asks_where_to_put_it_in_the_section(
    kodi: FakeKodi, favourites: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The favourites of Kodi have no proposed folders."""
    path = kodi.profile / "favourites.xml"
    path.write_text(path.read_text("utf-8").replace("a&amp;b+c è", "plugin://plugin.video.first/x"), encoding="utf-8")
    kodi.choices.append("Save here")

    kodi_page.copy_kodi_favourite(Request("/kodi/copy", 1, {"command": 'PlayMedia("plugin://plugin.video.first/x")'}))

    assert kodi.shown_choices == [["New folder...", "Save here"]]
    assert [item.name for item in library_store().load().folders()] == ["First"]


@pytest.mark.parametrize(
    ("removed", "expected"),
    [(True, (["Container.Refresh"], 0)), (False, ([], 1))],
)
def test_move_removes_the_entry_or_warns(
    kodi: FakeKodi,
    favourites: None,
    monkeypatch: pytest.MonkeyPatch,
    removed: bool,
    expected: tuple[list[str], int],
) -> None:
    """A failed removal keeps the copy and tells the user."""
    calls = fake_remove(monkeypatch, removed)
    kodi.choices.append(0)

    kodi_page.move_kodi_favourite(request())

    assert stored() == [COMMAND]
    assert calls == [COMMAND]
    builtins, warnings = expected
    assert kodi.builtins == builtins
    assert len([text for text in kodi.notifications if text.startswith("Copied, but")]) == warnings


def test_move_cancelled_removes_nothing(kodi: FakeKodi, favourites: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a folder nothing happens."""
    calls = fake_remove(monkeypatch, True)
    kodi.choices.append(-1)

    kodi_page.move_kodi_favourite(request())

    assert stored() == []
    assert calls == []
