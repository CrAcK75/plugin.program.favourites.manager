"""Tests of the routes."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from resources.lib.favmanager import main
from resources.lib.favmanager.kodi import addon
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID

BASE = "plugin://plugin.program.favourites.manager"


def run(path: str) -> None:
    """Run the plugin on a path with handle 1."""
    main.run([BASE + path, "1", ""])


def test_run_shows_the_root(kodi: FakeKodi) -> None:
    """The bare URL lists the root."""
    run("/")

    assert kodi.entries
    assert kodi.ended == [(1, True)]


def test_run_with_an_unknown_id_notifies_and_ends_the_directory(kodi: FakeKodi) -> None:
    """Expected failures are shown once."""
    run("/folder/nope")

    assert kodi.notifications == ["This item no longer exists"]
    assert kodi.ended == [(1, False)]


def test_run_with_an_unknown_route_ends_the_directory(kodi: FakeKodi) -> None:
    """Unknown paths are logged."""
    run("/nope")

    assert kodi.log == ["Unknown route /nope"]
    assert kodi.ended == [(1, False)]


def test_build_router_dispatches_every_route(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each registered pattern is matched."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "f")
        item = library.add_favourite(ROOT_ID, "a", "cmd")
    opened: list[bool] = []
    monkeypatch.setattr(addon, "open_settings", lambda: opened.append(True))
    router = main.build_router()

    for path in ("/", f"/folder/{folder.id}", f"/open/{item.id}", "/settings"):
        assert router.dispatch(Request(path, 1))

    assert opened == [True]
