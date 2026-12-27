"""Tests of the opening of the favourites."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features.open_item import open_command, open_favourite
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import NO_HANDLE, Request
from resources.lib.favmanager.model.item import ROOT_ID


def request(handle: int = NO_HANDLE) -> Request:
    """Create a request of an open route."""
    return Request("/open/x", handle)


def test_favourite_is_run_as_a_script(kodi: FakeKodi) -> None:
    """Without a handle the command is just executed."""
    with library_store().edit() as library:
        item = library.add_favourite(ROOT_ID, "Film", 'ActivateWindow(10025,"x",return)')

    open_favourite(request(), item.id)

    assert kodi.builtins == ['ActivateWindow(10025,"x",return)']
    assert kodi.resolved == []


def test_opening_a_folder_raises(kodi: FakeKodi) -> None:
    """Only favourites can be opened."""
    with pytest.raises(AddonError) as caught:
        open_favourite(request(), ROOT_ID)

    assert caught.value.code is ErrorCode.ITEM_NOT_FOUND


def test_play_media_from_a_widget_is_resolved(kodi: FakeKodi) -> None:
    """Kodi plays the resolved path itself."""
    open_command(request(1), 'PlayMedia("smb://a/b.mkv")')

    assert kodi.resolved == [(1, True, "smb://a/b.mkv")]
    assert kodi.builtins == []


@pytest.mark.parametrize(
    "command",
    ['ActivateWindow(10025,"x",return)', 'PlayMedia("smb://a/folder/")', 'PlayMedia("smb://a/List.M3U")'],
)
def test_other_commands_from_a_widget_fail_the_resolution_and_run(kodi: FakeKodi, command: str) -> None:
    """The handle is answered before running the command."""
    open_command(request(1), command)

    assert [(handle, succeeded) for handle, succeeded, _ in kodi.resolved] == [(1, False)]
    assert kodi.builtins == [command]


@pytest.mark.parametrize(
    "command",
    ['PlayMedia("plugin://plugin.video.gone/?a=1")', "RunScript(script.gone)", 'RunAddon("script.gone")'],
)
def test_missing_addon_is_notified_and_nothing_runs(kodi: FakeKodi, command: str) -> None:
    """The user learns which addon is needed."""
    open_command(request(), command)

    assert kodi.builtins == []
    assert len(kodi.notifications) == 1
    assert "gone" in kodi.notifications[0]


def test_script_file_needs_no_addon(kodi: FakeKodi) -> None:
    """A path of a script is not an addon id."""
    open_command(request(), "RunScript(special://x/run.py)")

    assert kodi.builtins == ["RunScript(special://x/run.py)"]
    assert kodi.notifications == []
