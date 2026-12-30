"""Shared pytest configuration: a fake Kodi for the modules that need one.

``pythonpath`` in ``pyproject.toml`` adds ``src/`` to ``sys.path``, so the modules are imported as in Kodi. The
``xbmc*`` modules come from Kodistubs, which has signatures but no behavior: the ``kodi`` fixture replaces the functions
used by the addon, records the calls and gives the answers prepared by the test.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
import xbmc
import xbmcgui
import xbmcplugin

from resources.lib.favmanager.kodi import addon, dialogs
from resources.lib.favmanager.remote.ftp_folder import FtpServer
from resources.lib.favmanager.remote.remote_settings import RemoteKind, RemoteSettings

pytest_plugins = ["fake_vfs"]

SOURCE_DIR = Path(__file__).resolve().parent.parent / "src"
ENGLISH_STRINGS = SOURCE_DIR / "resources" / "language" / "resource.language.en_gb" / "strings.po"
STRING_PATTERN = re.compile(r'msgctxt "#(\d+)"\nmsgid "(.*)"\n')


class FakeInfoTag:
    """Video or music tag of a list item."""

    def __init__(self) -> None:
        self.plot = ""
        self.file = ""
        self.title = ""
        self.year = 0
        self.media_type = ""

    def setPlot(self, plot: str) -> None:  # noqa: N802 - Kodi API
        self.plot = plot

    def getPlot(self) -> str:  # noqa: N802 - Kodi API
        return self.plot

    def setTitle(self, title: str) -> None:  # noqa: N802 - Kodi API
        self.title = title

    def setYear(self, year: int) -> None:  # noqa: N802 - Kodi API
        self.year = year

    def getYear(self) -> int:  # noqa: N802 - Kodi API
        return self.year

    def setMediaType(self, media_type: str) -> None:  # noqa: N802 - Kodi API
        self.media_type = media_type

    def getMediaType(self) -> str:  # noqa: N802 - Kodi API
        return self.media_type

    def getFilenameAndPath(self) -> str:  # noqa: N802 - Kodi API
        return self.file

    def getURL(self) -> str:  # noqa: N802 - Kodi API
        return self.file


class FakeListItem:
    """List item that keeps what the addon writes."""

    def __init__(self, label: str = "", label2: str = "", path: str = "", offscreen: bool = False) -> None:
        self.label = label
        self.path = path
        self.folder = False
        self.art: dict[str, str] = {}
        self.properties: dict[str, str] = {}
        self.menu: list[tuple[str, str]] = []
        self.video = FakeInfoTag()
        # Kodi creates the tag of an item when it is asked, and from then on the item is a video.
        self.has_video = False
        self.music = FakeInfoTag()

    def getLabel(self) -> str:  # noqa: N802 - Kodi API
        return self.label

    def getPath(self) -> str:  # noqa: N802 - Kodi API
        return self.path

    def isFolder(self) -> bool:  # noqa: N802 - Kodi API
        return self.folder

    def getArt(self, key: str) -> str:  # noqa: N802 - Kodi API
        return self.art.get(key, "")

    def setArt(self, art: dict[str, str]) -> None:  # noqa: N802 - Kodi API
        self.art.update(art)

    def getProperty(self, key: str) -> str:  # noqa: N802 - Kodi API
        return self.properties.get(key, "")

    def setProperty(self, key: str, value: str) -> None:  # noqa: N802 - Kodi API
        self.properties[key] = value

    def addContextMenuItems(self, items: list[tuple[str, str]]) -> None:  # noqa: N802 - Kodi API
        self.menu = list(items)

    def getVideoInfoTag(self) -> FakeInfoTag:  # noqa: N802 - Kodi API
        self.has_video = True
        return self.video

    def getMusicInfoTag(self) -> FakeInfoTag:  # noqa: N802 - Kodi API
        return self.music


@dataclass
class Entry:
    """One entry of the directory returned to Kodi."""

    url: str
    item: FakeListItem
    is_folder: bool


@dataclass
class FakeKodi:
    """What the addon did, and the answers of the user in the order of the questions."""

    profile: Path
    entries: list[Entry] = field(default_factory=list)
    contents: list[str] = field(default_factory=list)
    ended: list[tuple[int, bool]] = field(default_factory=list)
    resolved: list[tuple[int, bool, str]] = field(default_factory=list)
    builtins: list[str] = field(default_factory=list)
    notifications: list[str] = field(default_factory=list)
    told: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    shown_choices: list[list[str]] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)
    selected: list[int] = field(default_factory=list)
    # The index of an entry, or its label.
    choices: list[int | str] = field(default_factory=list)
    preselected: list[list[int]] = field(default_factory=list)
    multiple_choices: list[list[int] | None] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    confirms: list[bool] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    colours: list[str] = field(default_factory=list)
    true_conditions: set[str] = field(default_factory=set)
    show_commands: bool = True
    sync_enabled: bool = False
    window_enabled: bool = False
    addons: dict[str, tuple[str, str]] = field(default_factory=dict)
    working: list[str] = field(default_factory=list)
    remote: RemoteSettings = field(default_factory=lambda: RemoteSettings(RemoteKind.FOLDER, "", FtpServer("")))

    def labels(self) -> list[str]:
        """Return the labels of the directory entries."""
        return [entry.item.label for entry in self.entries]


@pytest.fixture
def kodi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeKodi:
    """Replace Kodi with a fake whose profile is a temporary folder."""
    fake = FakeKodi(profile=tmp_path / "profile")
    fake.profile.mkdir()
    strings = {int(number): text for number, text in STRING_PATTERN.findall(ENGLISH_STRINGS.read_text("utf-8"))}

    def translate_path(path: str) -> str:
        return path.replace("special://profile", fake.profile.as_posix())

    def choose(heading: str, labels: Any, selected: int = -1) -> int:
        fake.headings.append(heading)
        fake.selected.append(selected)
        fake.shown_choices.append(list(labels))
        answer = fake.choices.pop(0)
        return answer if isinstance(answer, int) else list(labels).index(answer)

    def choose_many(heading: str, labels: Any, selected: Any = ()) -> list[int] | None:
        fake.shown_choices.append(list(labels))
        fake.preselected.append(list(selected))
        return fake.multiple_choices.pop(0)

    def confirm(text: str) -> bool:
        fake.questions.append(text)
        return fake.confirms.pop(0)

    @contextlib.contextmanager
    def working(text: str) -> Iterator[None]:
        fake.working.append(text)
        yield

    def add_item(handle: int, url: str, listitem: Any, isFolder: bool = False, totalItems: int = 0) -> bool:  # noqa: N803
        fake.entries.append(Entry(url, listitem, isFolder))
        return True

    monkeypatch.setattr(addon, "get_string", lambda number: strings[number].replace('\\"', '"'))
    monkeypatch.setattr(addon, "translate_path", translate_path)
    monkeypatch.setattr(addon, "show_commands", lambda: fake.show_commands)
    monkeypatch.setattr(addon, "window_enabled", lambda: fake.window_enabled)
    monkeypatch.setattr(addon, "sync_enabled", lambda: fake.sync_enabled)
    monkeypatch.setattr(addon, "installed_addon", lambda key: fake.addons.get(key))  # noqa: PLW0108 - a test can replace it
    monkeypatch.setattr(addon, "device_name", lambda: "Living room")
    monkeypatch.setattr(addon, "remote_settings", lambda: fake.remote)
    monkeypatch.setattr(addon, "save_remote_kind", lambda kind: setattr(fake, "remote", replace(fake.remote, kind=kind)))
    monkeypatch.setattr(dialogs, "working", working)
    monkeypatch.setattr(addon, "log", lambda message, *args, **_: fake.log.append(message % args if args else message))
    monkeypatch.setattr(dialogs, "notify", lambda text, error=False: fake.notifications.append(text))
    monkeypatch.setattr(dialogs, "tell", fake.told.append)
    monkeypatch.setattr(dialogs, "confirm", confirm)
    monkeypatch.setattr(dialogs, "choose", choose)
    monkeypatch.setattr(dialogs, "context_menu", lambda labels: choose("", labels))
    monkeypatch.setattr(dialogs, "choose_many", choose_many)
    monkeypatch.setattr(dialogs, "ask_text", lambda heading, current="": fake.texts.pop(0))
    monkeypatch.setattr(dialogs, "choose_image", lambda heading: fake.paths.pop(0))
    monkeypatch.setattr(dialogs, "choose_colour", lambda heading, current="": fake.colours.pop(0))
    monkeypatch.setattr(xbmc, "executebuiltin", lambda function, wait=False: fake.builtins.append(function))
    monkeypatch.setattr(xbmc, "getCondVisibility", lambda condition: condition in fake.true_conditions)
    monkeypatch.setattr(xbmcgui, "ListItem", FakeListItem)
    monkeypatch.setattr(xbmcplugin, "addDirectoryItem", add_item)
    monkeypatch.setattr(xbmcplugin, "setContent", lambda handle, content: fake.contents.append(content))
    monkeypatch.setattr(
        xbmcplugin,
        "endOfDirectory",
        lambda handle, succeeded=True, **_: fake.ended.append((handle, succeeded)),
    )
    monkeypatch.setattr(
        xbmcplugin,
        "setResolvedUrl",
        lambda handle, succeeded, listitem: fake.resolved.append((handle, succeeded, listitem.getPath())),
    )
    return fake
