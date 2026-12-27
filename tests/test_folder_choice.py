"""Tests of the choice of the folder for what comes from an addon."""

from __future__ import annotations

import json
from typing import Any

import pytest

from conftest import FakeKodi, FakeListItem
from fake_vfs import FakeVfs
from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.features.add_item import Candidate, add_candidate, add_from_context
from resources.lib.favmanager.formats.proposed_folders import ProposedFolder
from resources.lib.favmanager.kodi import dialogs
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.section import proposed_folder_id, section_id

ADDON = "plugin.video.first"
SECTION = section_id(ADDON)
BLUE, RED = proposed_folder_id(SECTION, "blue"), proposed_folder_id(SECTION, "red")
PROPOSED = (ProposedFolder("blue", "Blue"), ProposedFolder("red", "Red"))
NEW, HERE = "New folder...", "Save here"


def add(title: str = "Title", folders: tuple[ProposedFolder, ...] = PROPOSED) -> bool:
    """Add a page of the addon."""
    return add_candidate(Candidate(title, f'PlayMedia("plugin://{ADDON}/{title}")', folders=folders))


def load() -> Library:
    """Return the saved library."""
    return library_store().load()


def tree(folder_id: str = ROOT_ID) -> dict[str, Any]:
    """Return the shown content of a folder: a dictionary for each folder and None for each favourite."""
    return {item.name: tree(item.id) if item.is_folder else None for item in load().shown_children(folder_id)}


@pytest.fixture
def section(kodi: FakeKodi) -> None:
    """Create the section with the folder "Mine", which contains "Deep"."""
    with library_store().edit() as library:
        library.ensure_folder(SECTION, "First", "")
        library.add_folder(library.add_folder(SECTION, "Mine").id, "Deep")


def folder_id(name: str) -> str:
    """Return the id of the folder with a name."""
    return next(item.id for item in load().items() if item.name == name)


def test_first_addition_offers_the_proposed_folders_and_creates_only_the_chosen_one(kodi: FakeKodi) -> None:
    """The recommended folder is the first one and is already selected."""
    kodi.choices.append("Red")

    assert add()

    assert kodi.shown_choices == [["Blue", "Red", NEW, HERE]]
    assert (kodi.headings, kodi.selected) == (["First"], [0])
    assert tree() == {"First": {"Red": {"Title": None}}}
    assert load().get(RED).parent == SECTION
    assert kodi.notifications == ['Added to "Red"']


def test_without_proposals_the_list_has_only_the_folders_of_the_user(kodi: FakeKodi, section: None) -> None:
    """Nothing is selected and other sections are not offered."""
    with library_store().edit() as library:
        library.add_folder(ROOT_ID, "Outside")
    kodi.choices.append(HERE)

    assert add(folders=())

    assert kodi.shown_choices == [["Mine", NEW, HERE]]
    assert kodi.selected == [-1]
    assert tree()["First"] == {"Mine": {"Deep": {}}, "Title": None}


def test_folder_with_subfolders_is_opened_without_proposals(kodi: FakeKodi, section: None) -> None:
    """The title tells where the user is; a folder without subfolders is the last step."""
    kodi.choices += ["Mine", HERE, "Mine", "Deep"]

    assert add("One")
    assert add("Two")

    assert kodi.shown_choices[:2] == [["Blue", "Red", "Mine", NEW, HERE], ["Deep", NEW, HERE]]
    assert kodi.headings[:2] == ["First", "First / Mine"]
    assert kodi.selected[:2] == [0, -1]
    assert tree() == {"First": {"Mine": {"Deep": {"Two": None}, "One": None}}}


def test_new_folder_is_created_in_the_current_level(kodi: FakeKodi, section: None) -> None:
    """In the section and below it."""
    kodi.choices += [NEW, "Mine", NEW]
    kodi.texts += ["Top", "Low"]

    assert add("One")
    assert add("Two")

    assert tree() == {"First": {"Mine": {"Deep": {}, "Low": {"Two": None}}, "Top": {"One": None}}}


def test_new_folder_creates_the_missing_section(kodi: FakeKodi) -> None:
    """One change creates everything."""
    kodi.choices.append(NEW)
    kodi.texts.append("Top")

    assert add()

    assert tree() == {"First": {"Top": {"Title": None}}}


def test_new_folder_with_the_name_of_an_offered_one_is_that_one(kodi: FakeKodi, section: None) -> None:
    """No doubles, and a proposed folder keeps its id."""
    kodi.choices += [NEW, NEW]
    kodi.texts += ["blue", "MINE"]

    assert add("One")
    assert add("Two")

    assert tree() == {"First": {"Mine": {"Deep": {}, "Two": None}, "Blue": {"One": None}}}
    assert load().contains(BLUE)


@pytest.mark.parametrize("answers", [[-1], [NEW], ["Mine", -1], ["Mine", NEW]])
def test_cancelling_leaves_nothing(kodi: FakeKodi, section: None, answers: list[int | str]) -> None:
    """At every level, in the lists and in the keyboard."""
    kodi.choices += answers
    kodi.texts.append("")
    before = load().items()

    assert not add()

    assert load().items() == before
    assert kodi.choices == []
    assert kodi.notifications == []


@pytest.mark.parametrize("answer", [-1, NEW])
def test_cancelling_the_first_addition_creates_no_section(kodi: FakeKodi, vfs: FakeVfs, answer: int | str) -> None:
    """Not even the copy of its icon."""
    (vfs.root / "icon.png").write_bytes(b"picture")
    kodi.addons = {ADDON: ("First TV", vfs.url + "icon.png")}
    kodi.choices.append(answer)
    kodi.texts.append("")

    assert not add()

    assert not load().contains(SECTION)
    assert kodi.headings == ["First TV"]
    assert [path for path in kodi.profile.rglob("*") if path.is_file()] == []


def test_existing_proposed_folder_appears_once_with_its_current_name(kodi: FakeKodi) -> None:
    """Also when the user renamed it, and it opens when it has subfolders."""
    kodi.choices += ["Blue", "Azure", HERE]
    assert add("One")
    with library_store().edit() as library:
        library.update(BLUE, name="Azure")
        library.add_folder(BLUE, "Sky")

    assert add("Two")

    assert kodi.shown_choices[1:] == [["Azure", "Red", NEW, HERE], ["Sky", NEW, HERE]]
    assert tree() == {"First": {"Azure": {"One": None, "Sky": {}, "Two": None}}}


def test_folder_of_the_user_with_the_same_name_replaces_the_proposed_one(kodi: FakeKodi, section: None) -> None:
    """It takes the place of the proposal, first and selected."""
    with library_store().edit() as library:
        library.update(folder_id("Mine"), name="blue")
    kodi.choices += ["blue", HERE]

    assert add()

    assert kodi.shown_choices[0] == ["blue", "Red", NEW, HERE]
    assert not load().contains(BLUE)
    assert tree() == {"First": {"blue": {"Deep": {}, "Title": None}}}


def test_two_existing_folders_with_the_same_name_appear_once(kodi: FakeKodi, section: None) -> None:
    """The proposed one wins."""
    with library_store().edit() as library:
        library.update(folder_id("Mine"), name="Blue")
        library.ensure_folder(BLUE, "Blue", parent=SECTION)
    kodi.choices.append("Blue")

    assert add()

    assert kodi.shown_choices == [["Blue", "Red", NEW, HERE]]
    assert load().children(BLUE)[0].name == "Title"


def test_hidden_proposed_folder_is_shown_again(kodi: FakeKodi, section: None) -> None:
    """As for a hidden section; its content stays."""
    kodi.choices += ["Blue", "Blue"]
    add("One")
    with library_store().edit() as library:
        library.update(BLUE, hidden=True)

    assert add("Two")

    assert kodi.shown_choices[1] == ["Blue", "Red", "Mine", NEW, HERE]
    assert tree(BLUE) == {"One": None, "Two": None}


@pytest.mark.parametrize("with_the_section", [False, True])
def test_proposed_folder_in_the_trash_comes_back_empty(kodi: FakeKodi, with_the_section: bool) -> None:
    """Its name is kept and its old content stays in the trash."""
    kodi.choices += ["Blue", "Azure"]
    add("One")
    with library_store().edit() as library:
        library.update(BLUE, name="Azure")
        library.delete(SECTION if with_the_section else BLUE)

    assert add("Two")

    assert kodi.shown_choices[1] == ["Azure", "Red", NEW, HERE]
    assert tree() == {"First": {"Azure": {"Two": None}}}
    assert "One" in {item.name for item in load().trash()}


def test_proposed_folder_moved_elsewhere_is_still_used_there(kodi: FakeKodi, section: None) -> None:
    """Its label tells where it is, and a missing section is not created for it."""
    with library_store().edit() as library:
        library.ensure_folder(BLUE, "Blue", parent=library.add_folder(ROOT_ID, "Cinema").id)
        library.delete(SECTION)
        library.purge([SECTION])
    kodi.choices.append("Cinema / Blue")

    assert add()

    assert kodi.shown_choices == [["Cinema / Blue", "Red", NEW, HERE]]
    assert tree() == {"Cinema": {"Blue": {"Title": None}}}


@pytest.mark.parametrize("trashed", [False, True])
def test_proposed_folder_inside_a_folder_that_is_not_shown_returns_to_the_section(
    kodi: FakeKodi, section: None, trashed: bool
) -> None:
    """The folder that the user hid or deleted stays so."""
    with library_store().edit() as library:
        outside = library.add_folder(ROOT_ID, "Cinema").id
        library.ensure_folder(BLUE, "Blue", parent=outside)
        library.update(outside, **{"deleted" if trashed else "hidden": True})
    kodi.choices.append("Blue")

    assert add()

    assert tree() == {"First": {"Mine": {"Deep": {}}, "Blue": {"Title": None}}}


def test_subfolders_of_a_hidden_section_are_offered(kodi: FakeKodi, section: None) -> None:
    """Choosing one shows the section again."""
    with library_store().edit() as library:
        library.update(SECTION, hidden=True)
        library.update(folder_id("Deep"), hidden=True)
    kodi.choices.append("Mine")

    assert add(folders=())

    assert kodi.shown_choices == [["Mine", NEW, HERE]]
    assert tree() == {"First": {"Mine": {"Title": None}}}


def test_folder_deleted_during_the_choice_changes_nothing(
    kodi: FakeKodi, section: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The library is open only after the dialogs; the failure is an expected one."""
    mine = folder_id("Mine")

    def choose(heading: str, labels: list[str], selected: int = -1) -> int:
        with library_store().edit() as library:
            library.delete(mine)
        return len(labels) - 1 if "Deep" in labels else labels.index("Mine")

    monkeypatch.setattr(dialogs, "choose", choose)
    with library_store().edit() as library:
        library.update(folder_id("Deep"), hidden=True)

    with pytest.raises(AddonError):
        add()

    assert tree() == {"First": {}}


def context_item(value: str | None, path: str = f"plugin://{ADDON}/title") -> Any:
    """Create the item of the context menu with a value of the property."""
    item = FakeListItem("Title", path=path)
    if value is not None:
        item.setProperty("favourites.folders", value)
    return item


def test_context_menu_reads_the_property_of_the_item(kodi: FakeKodi) -> None:
    """The name of the property is part of the contract with the other addons."""
    kodi.choices.append("Blue")

    add_from_context(context_item(json.dumps([{"id": "blue", "name": "Blue"}])), 10025)

    assert tree() == {"First": {"Blue": {"Title": None}}}
    assert kodi.log == []


@pytest.mark.parametrize("value", [None, "secret", "[" * 9000])
def test_missing_or_wrong_property_offers_the_plain_list(kodi: FakeKodi, value: str | None) -> None:
    """The user sees no error and the value never goes to the log."""
    kodi.choices.append(HERE)

    add_from_context(context_item(value), 10025)

    assert kodi.shown_choices == [[NEW, HERE]]
    assert kodi.notifications == ['Added to "First"']
    assert kodi.log == ([] if value is None else ["No valid folder in the property favourites.folders of the item"])


def test_property_of_an_item_without_an_addon_is_ignored(kodi: FakeKodi) -> None:
    """The choice among all the folders does not change."""
    kodi.choices.append(0)

    add_from_context(context_item(json.dumps([{"id": "blue", "name": "Blue"}]), "smb://a/b.mkv"), 10025)

    assert kodi.shown_choices == [["Favourites Manager", NEW]]
    assert tree() == {"Title": None}


def test_icon_of_the_section_is_copied_only_when_it_is_created(kodi: FakeKodi, vfs: FakeVfs) -> None:
    """The choice of a proposed folder creates the complete section."""
    (vfs.root / "icon.png").write_bytes(b"picture")
    kodi.addons = {ADDON: ("First TV", vfs.url + "icon.png")}
    kodi.choices.append("Blue")

    assert add()

    assert image_store().read(load().get(SECTION).icon) == b"picture"
