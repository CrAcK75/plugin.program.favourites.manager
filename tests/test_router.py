"""Tests of the router and of the access to the library."""

from __future__ import annotations

from urllib.parse import urlsplit

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import ErrorCode
from resources.lib.favmanager.kodi.library_access import ERROR_STRINGS, library_store
from resources.lib.favmanager.kodi.router import Request, Router, parse_request, url_for
from resources.lib.favmanager.model.item import ROOT_ID


def recording_router(calls: list[tuple[str, dict[str, str]]]) -> Router:
    """Create a router whose views record their arguments."""
    router = Router()
    router.add("/", lambda request: calls.append(("root", {})))
    router.add("/folder/<item_id>", lambda request, item_id: calls.append(("folder", {"item_id": item_id})))
    router.add("/open", lambda request: calls.append(("open", dict(request.query))))
    return router


def test_dispatch_of_the_root_and_of_a_variable_segment() -> None:
    """The segment reaches the view by name, a trailing slash is ignored."""
    calls: list[tuple[str, dict[str, str]]] = []
    router = recording_router(calls)

    assert router.dispatch(Request("/"))
    assert router.dispatch(Request("/folder/abc"))
    assert router.dispatch(Request("/folder/abc/"))

    assert calls == [("root", {}), ("folder", {"item_id": "abc"}), ("folder", {"item_id": "abc"})]


def test_dispatch_of_an_unknown_path_returns_false() -> None:
    """No route, no call."""
    calls: list[tuple[str, dict[str, str]]] = []

    assert not recording_router(calls).dispatch(Request("/nope"))
    assert calls == []


def test_command_survives_url_building_and_parsing(kodi: FakeKodi) -> None:
    """A command with special characters comes back unchanged."""
    command = 'PlayMedia("a&b+c è")'
    url = url_for("/open", command=command)
    parts = urlsplit(url)
    request = parse_request([f"{parts.scheme}://{parts.netloc}{parts.path}", "3", f"?{parts.query}"])
    calls: list[tuple[str, dict[str, str]]] = []

    assert recording_router(calls).dispatch(request)
    assert request.handle == 3
    assert calls == [("open", {"command": command})]


def test_error_strings_cover_every_code() -> None:
    """Every error has a text."""
    assert set(ERROR_STRINGS) == set(ErrorCode)


def test_library_store_saves_in_the_profile(kodi: FakeKodi) -> None:
    """The library file is in the addon data folder."""
    with library_store().edit() as library:
        library.add_folder(ROOT_ID, "x")

    assert list(kodi.profile.rglob("library.json"))
