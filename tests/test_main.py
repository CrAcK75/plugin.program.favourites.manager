"""Tests of the routes."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit

import pytest

from conftest import SOURCE_DIR, FakeKodi
from resources.lib.favmanager import main
from resources.lib.favmanager.features import browse, kodi_page, trash
from resources.lib.favmanager.kodi import addon, windows
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings
from resources.lib.favmanager.window import launcher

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


@pytest.mark.parametrize(("enabled", "shown", "opened"), [(True, True, 1), (True, False, 0), (False, True, 0)])
def test_main_page_opens_the_interface_only_for_the_user_who_wants_it(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch, enabled: bool, shown: bool, opened: int) -> None:
    """The entries of the page are always there: a widget reads them too."""
    calls: list[launcher.Commands] = []
    kodi.window_enabled = enabled
    monkeypatch.setattr(windows, "wait_until_shown", lambda url: shown and url == f"{BASE}/")
    monkeypatch.setattr(launcher, "open_window", calls.append)
    run("/")

    assert len(calls) == opened
    assert kodi.entries
    assert kodi.ended == [(1, True)]


def test_the_other_pages_never_open_the_interface(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Widgets and other addons open them."""
    kodi.window_enabled = True
    monkeypatch.setattr(launcher, "open_window", lambda commands: pytest.fail("opened"))

    for path in ("/folder/root", "/addon/plugin.video.x"):
        run(path)

    assert kodi.ended == [(1, True)] * 2


def test_run_url_serves_a_command_and_shows_its_failure(kodi: FakeKodi) -> None:
    """The interface runs the same URLs of the classic pages, with their query."""
    main.run_url(f"{BASE}/kodi/open?command=PlayMedia%28%22a%2C+b.mkv%22%29")
    main.run_url(f"{BASE}/open/nope")

    assert kodi.builtins == ['PlayMedia("a, b.mkv")']
    assert kodi.notifications == ["This item no longer exists"]


def test_build_router_dispatches_every_route(kodi: FakeKodi, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each registered pattern is matched."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "f")
        item = library.add_favourite(ROOT_ID, "a", "cmd")
    opened: list[bool] = []
    monkeypatch.setattr(addon, "open_settings", lambda: opened.append(True))
    monkeypatch.setattr(launcher, "open_window", lambda commands: opened.append(True))
    router = main.build_router()

    for path in ("/", f"/folder/{folder.id}", f"/open/{item.id}", "/addon/plugin.video.x", "/settings", "/window"):
        assert router.dispatch(Request(path, 1))

    assert opened == [True, True]


def test_every_written_url_has_a_route(kodi: FakeKodi) -> None:
    """Menus, commands, the Kodi page and the settings point to registered routes."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "f")
        favourite = library.add_favourite(ROOT_ID, "a", "cmd")
        library.delete(library.add_favourite(ROOT_ID, "deleted", "cmd").id)
    (kodi.profile / "favourites.xml").write_text('<favourites><favourite name="x">PlayMedia(y)</favourite></favourites>', encoding="utf-8")
    kodi.sync_enabled = True
    library = library_store().load()
    root = library.get(ROOT_ID)
    trash.show_trash(Request("/trash", 1))
    kodi_page.show_kodi_favourites(Request("/kodi", 1))
    commands = []
    urls = [entry.url for entry in kodi.entries]
    urls += [url for item in (folder, favourite) for _, url in browse.item_menu(item, root)]
    for entry in browse.commands(library, root):
        urls.append(entry.url)
        urls += [url for _, url in entry.menu]
    for entry in kodi.entries:
        commands += [command for _, command in entry.item.menu]
    settings = ET.parse(SOURCE_DIR / "resources" / "settings.xml").getroot()
    commands += [data.text or "" for data in settings.iter("data")]
    for command in commands:
        match = re.fullmatch(r"RunPlugin\((.*)\)", command)
        assert match, command
        urls.append(match.group(1))

    patterns = [pattern for pattern, _ in main.build_router()._routes]
    for url in urls:
        path = unquote(urlsplit(url).path).rstrip("/") or "/"
        assert any(pattern.fullmatch(path) for pattern in patterns), url


@pytest.mark.parametrize("path", ["/sync", "/backup", "/backup/test", "/backup/folder", "/restore"])
@pytest.mark.parametrize("answer", [True, False])
def test_without_destination_the_commands_propose_the_settings(kodi: FakeKodi, path: str, answer: bool) -> None:
    """Nothing went wrong: no error is shown."""
    kodi.confirms = [answer]
    main.run([BASE + path, "-1", ""])

    assert kodi.questions == ["First choose where to save the backups and the shared favourites. Open the settings now?"]
    assert kodi.notifications == []
    opened = ["Addon.OpenSettings(plugin.program.favourites.manager)", "SetFocus(-199)"]
    assert kodi.builtins == (opened if answer else [])


@pytest.mark.parametrize("path", ["/sync", "/backup/test", "/backup/folder"])
@pytest.mark.parametrize("answer", [True, False])
def test_without_the_addon_for_sftp_its_installation_is_proposed(kodi: FakeKodi, path: str, answer: bool) -> None:
    """The settings do not cover the question."""
    kodi.remote = RemoteSettings(RemoteKind.SFTP, "", FtpServer("host"))
    kodi.confirms = [answer]
    main.run([BASE + path, "-1", ""])

    assert kodi.questions == ['SFTP needs the Kodi add-on "SFTP support". Install it now?']
    assert kodi.notifications == []
    assert [entry for entry in kodi.builtins if "RunPlugin" not in entry] == (["InstallAddon(vfs.sftp)"] if answer else [])
