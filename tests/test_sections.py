"""Tests of the sections of the addons."""

from __future__ import annotations

import pytest

from conftest import FakeKodi
from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import sections
from resources.lib.favmanager.features.add_item import Candidate, add_candidate
from resources.lib.favmanager.kodi import addon, icons
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID, Item
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.section import name_from_id, section_id

FIRST, SECOND = "plugin.video.first", "plugin.video.second-tv"
SECTION = section_id(FIRST)


def candidate(addon_id: str = FIRST, title: str = "Film") -> Candidate:
    """Create a candidate that opens a page of an addon."""
    return Candidate(title, f'ActivateWindow(10025,"plugin://{addon_id}/{title}",return)')


def load() -> Library:
    """Return the saved library."""
    return library_store().load()


def names(items: list[Item]) -> list[str]:
    """Return the names of some items."""
    return [item.name for item in items]


def test_section_id_is_the_same_on_every_device_and_never_changes() -> None:
    """The value is written in the libraries of the users."""
    assert section_id("plugin.video.wltv") == "f5a23ddc-4703-5d5f-b1bb-b7a04ab64442"
    assert section_id("Plugin.Video.WLTV") == section_id("plugin.video.wltv")
    assert section_id("plugin.video.wltvext") != section_id("plugin.video.wltv")


@pytest.mark.parametrize(
    ("addon_id", "name"),
    [
        ("plugin.video.wltvhelper", "Wltvhelper"),
        ("plugin.video.some-name_tv", "Some Name Tv"),
        ("script.module.a.b", "A B"),
        ("plugin.video", "Video"),
    ],
)
def test_name_from_id(addon_id: str, name: str) -> None:
    """The parts that tell the kind of addon are dropped."""
    assert name_from_id(addon_id) == name


def test_items_of_two_addons_go_to_their_sections_without_questions(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """The first addition creates the section with the name and a copy of the icon of the addon."""
    (vfs.root / "icon.png").write_bytes(b"picture")
    kodi.addons = {FIRST: ("First TV", vfs.url + "icon.png")}

    assert add_candidate(candidate())
    assert add_candidate(candidate(title="Series"))
    assert add_candidate(candidate(SECOND))

    library = load()
    first, second = library.children(ROOT_ID)
    assert (first.id, first.name) == (SECTION, "First TV")
    assert image_store().read(first.icon) == b"picture"
    assert (second.name, second.icon) == ("Second Tv", icons.ADDON)
    assert names(library.children(first.id)) == ["Film", "Series"]
    assert names(library.children(second.id)) == ["Film"]
    assert kodi.shown_choices == []
    assert kodi.notifications == ['Added to "First TV"', 'Added to "First TV"', 'Added to "Second Tv"']


def test_unusable_icon_of_an_installed_addon_is_replaced(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """The favourite is added anyway."""
    kodi.addons = {FIRST: ("First TV", vfs.url + "missing.png")}

    assert add_candidate(candidate())

    assert load().get(SECTION).icon == icons.ADDON


def test_renamed_and_moved_section_is_still_found(kodi: FakeKodi) -> None:
    """The id decides, not the name nor the place."""
    add_candidate(candidate())
    with library_store().edit() as library:
        library.update(SECTION, name="Mine")
        library.move(SECTION, library.add_folder(ROOT_ID, "TV").id)

    add_candidate(candidate(title="Series"))

    assert names(load().children(SECTION)) == ["Film", "Series"]
    assert names(load().children(ROOT_ID)) == ["TV"]
    assert kodi.notifications[-1] == 'Added to "Mine"'


@pytest.fixture
def with_subfolder(kodi: FakeKodi) -> str:
    """Create the section with the shown subfolder "Sub" and a hidden one; return the id of the first."""
    with library_store().edit() as library:
        library.ensure_section(SECTION, "First TV", "")
        library.move(SECTION, library.add_folder(ROOT_ID, "TV").id)
        sub = library.add_folder(SECTION, "Sub")
        library.update(library.add_folder(SECTION, "hidden").id, hidden=True)
    return sub.id


def test_section_with_subfolders_asks_among_them(kodi: FakeKodi, with_subfolder: str) -> None:
    """The section comes first; hidden folders are not offered."""
    kodi.choices += [0, 1]

    add_candidate(candidate())
    add_candidate(candidate())

    assert kodi.shown_choices[0] == ["First TV", "First TV / Sub", "Other folder..."]
    assert "Film" in names(load().children(SECTION))
    assert names(load().children(with_subfolder)) == ["Film"]


@pytest.mark.parametrize(("answers", "added"), [([2, 0], True), ([2, -1], False), ([-1], False)])
def test_other_folder_and_cancel(kodi: FakeKodi, with_subfolder: str, answers: list[int], added: bool) -> None:
    """The second list contains every folder."""
    kodi.choices += answers

    assert add_candidate(candidate()) is added
    assert ("Film" in names(load().children(ROOT_ID))) is added
    assert kodi.choices == []


def test_hidden_section_and_hidden_favourite_are_shown_again(kodi: FakeKodi) -> None:
    """Adding something means that the user wants to see it."""
    add_candidate(candidate())
    with library_store().edit() as library:
        library.update(library.children(SECTION)[0].id, hidden=True)
        library.update(SECTION, hidden=True)

    add_candidate(candidate())
    add_candidate(candidate())

    assert names(load().shown_children(SECTION)) == ["Film"]
    assert kodi.notifications[1:] == ['Added to "First"', 'Already in "First"']


@pytest.mark.parametrize("inside_a_folder", [False, True])
def test_section_in_the_trash_comes_back_without_its_old_content(kodi: FakeKodi, inside_a_folder: bool) -> None:
    """The old content can still be restored, one item at a time."""
    add_candidate(candidate())
    with library_store().edit() as library:
        old = library.children(SECTION)[0]
        folder = library.add_folder(ROOT_ID, "TV")
        if inside_a_folder:
            library.move(SECTION, folder.id)
        library.delete(folder.id if inside_a_folder else SECTION)

    add_candidate(candidate(title="Series"))

    library = load()
    assert library.get(SECTION).parent == ROOT_ID
    assert names(library.children(SECTION)) == ["Series"]
    assert old.id in {item.id for item in library.trash()}


def test_section_inside_a_hidden_folder_moves_to_the_root(kodi: FakeKodi) -> None:
    """The folder that the user hid stays hidden."""
    add_candidate(candidate())
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "TV")
        library.move(SECTION, folder.id)
        library.update(folder.id, hidden=True)

    add_candidate(candidate(title="Series"))

    assert names(load().shown_children(ROOT_ID)) == ["First"]


@pytest.mark.parametrize("command", ['PlayMedia("smb://a/b.mkv")', f'RunPlugin("plugin://{addon.ADDON_ID}/folder/x")'])
def test_items_without_another_addon_ask_for_the_folder(kodi: FakeKodi, command: str) -> None:
    """Files and the pages of this addon have no section."""
    kodi.choices.append(0)

    add_candidate(Candidate("Film", command))

    assert names(load().children(ROOT_ID)) == ["Film"]
    assert kodi.shown_choices == [["Favourites Manager", "New folder..."]]


def show(addon_id: str = FIRST) -> None:
    """Open the page of a section with a handle."""
    sections.show_section(Request(f"/addon/{addon_id}", 1), addon_id)


def test_page_shows_the_section(kodi: FakeKodi) -> None:
    """The same page as its folder."""
    add_candidate(candidate())

    show()

    assert kodi.labels()[0] == "Film"
    assert kodi.ended == [(1, True)]


def test_page_without_a_section_is_empty_and_creates_nothing(kodi: FakeKodi) -> None:
    """Other addons can always open it."""
    show()

    assert kodi.entries == []
    assert kodi.ended == [(1, True)]
    assert not load().contains(SECTION)


def test_page_of_a_section_in_the_trash_or_hidden_shows_no_favourites(kodi: FakeKodi) -> None:
    """No error in the addon that opens the page."""
    add_candidate(candidate())
    kodi.show_commands = False
    with library_store().edit() as library:
        library.update(SECTION, hidden=True)
    show()
    with library_store().edit() as library:
        library.delete(SECTION)
    show()

    assert kodi.entries == []
    assert kodi.ended == [(1, True)] * 2


def test_page_of_a_wrong_id_raises(kodi: FakeKodi) -> None:
    """The text is not the id of an addon."""
    with pytest.raises(AddonError) as caught:
        show("nope")

    assert caught.value.code is ErrorCode.ITEM_NOT_FOUND


def test_two_devices_create_the_same_section() -> None:
    """The libraries can be joined without duplicates."""
    first, second = Library(), Library()
    for library in (first, second):
        library.ensure_section(SECTION, "First TV", "")

    assert first.add_missing(second.items()) == 0


def test_installed_addon_reads_name_and_icon_and_knows_the_missing_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    """Kodi raises an error for an addon that is not installed."""

    class FakeAddon:
        def __init__(self, addon_id: str) -> None:
            if addon_id != FIRST:
                raise RuntimeError(f"Unknown addon id '{addon_id}'.")

        def getAddonInfo(self, key: str) -> str:  # noqa: N802 - Kodi API
            return {"name": "First TV", "icon": "/addons/first/icon.png"}[key]

    monkeypatch.setattr(addon.xbmcaddon, "Addon", FakeAddon)

    assert addon.installed_addon(FIRST) == ("First TV", "/addons/first/icon.png")
    assert addon.installed_addon(SECOND) is None
