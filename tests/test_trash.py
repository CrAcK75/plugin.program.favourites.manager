"""Tests of the trash."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace

import pytest

from conftest import FakeKodi
from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import browse, trash
from resources.lib.favmanager.kodi import addon, icons
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.model.library import Library, now_ms
from resources.lib.favmanager.storage.file_lock import exclusive_lock
from resources.lib.favmanager.storage.image_store import ImageStore
from resources.lib.favmanager.storage.library_store import LIBRARY_FILE, LOCK_FILE, LibraryStore

BASE = "plugin://plugin.program.favourites.manager"
REQUEST = Request("/trash", 1)
DAY_MS = 24 * 60 * 60 * 1000


@pytest.fixture
def ids(kodi: FakeKodi) -> dict[str, str]:
    """Create "kept", then delete "film" (in the root), "inside" and its "folder"; return the ids by name."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "folder")
        items = [
            folder,
            library.add_favourite(folder.id, "inside", "cmd"),
            library.add_favourite(ROOT_ID, "film", "cmd"),
            library.add_favourite(ROOT_ID, "kept", "cmd"),
        ]
        ids = {item.name: item.id for item in items}
        for moment, name in enumerate(("film", "inside", "folder")):
            library.delete(ids[name])
            age(library, ids[name], days=3 - moment)
    return ids


def age(library: Library, item_id: str, days: float | None) -> None:
    """Change when an item went into the trash; None forgets it."""
    item = library._items[item_id]
    stamps = {name: value for name, value in item.stamps.items() if name != "deleted"}
    if days is not None:
        stamps["deleted"] = now_ms() - int(days * DAY_MS)
    library._items[item_id] = replace(item, stamps=stamps)


def names() -> list[str]:
    """Return the names of the items out of the trash."""
    return [item.name for item in library_store().load().descendants(ROOT_ID)]


def trashed() -> list[str]:
    """Return the names listed in the trash."""
    return [item.name for item in library_store().load().trash()]


def test_page_lists_the_last_deleted_first_with_the_commands(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """Every entry can be restored or deleted for good."""
    trash.show_trash(REQUEST)

    assert kodi.labels() == ["folder", "inside", "film", "Restore several...", "Empty the trash"]
    folder = kodi.entries[0]
    assert (folder.url, folder.is_folder) == (f"{BASE}/trash/open/{ids['folder']}", False)
    assert folder.item.art["icon"] == icons.FOLDER
    assert [command for _, command in folder.item.menu] == [
        f"RunPlugin({BASE}/trash/restore/{ids['folder']})",
        f"RunPlugin({BASE}/trash/purge/{ids['folder']})",
    ]
    assert folder.item.properties["description"].endswith("It is removed for good after 30 days.")


def test_root_shows_the_trash_only_when_it_contains_something(kodi: FakeKodi) -> None:
    """A new user does not see an empty trash."""
    with library_store().edit() as library:
        item = library.add_favourite(ROOT_ID, "film", "cmd")
    browse.show_root(Request("/", 1))
    assert "Trash" not in kodi.labels()

    with library_store().edit() as library:
        library.delete(item.id)
    browse.show_root(Request("/", 1))
    assert "Trash" in kodi.labels()


@pytest.mark.parametrize(
    ("name", "expected", "place"),
    [("folder", ["folder", "kept"], "Favourites Manager"), ("inside", ["kept", "inside"], "Favourites Manager")],
)
def test_restore(kodi: FakeKodi, ids: dict[str, str], name: str, expected: list[str], place: str) -> None:
    """The item goes back to its place, or to the root when its folder is still in the trash."""
    kodi.choices.append(0)

    trash.open_trashed(REQUEST, ids[name])

    assert names() == expected
    assert kodi.notifications == [f'Restored to "{place}"']
    assert kodi.builtins == ["Container.Refresh"]


def test_restore_many_keeps_the_content_in_its_folder(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The folder comes back before its content, whatever the order of the list."""
    kodi.multiple_choices.append([0, 1])

    trash.restore_many(REQUEST)

    library = library_store().load()
    assert library.get(ids["inside"]).parent == ids["folder"]
    assert kodi.shown_choices == [["folder", "inside", "film"]]
    assert kodi.notifications == ["Items restored: 2"]
    assert trashed() == ["film"]


def test_purge_and_empty_ask_first(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """The items disappear from the file."""
    kodi.confirms += [True, True]
    kodi.choices.append(1)

    trash.open_trashed(REQUEST, ids["film"])
    assert trashed() == ["folder", "inside"]
    trash.empty(REQUEST)

    assert kodi.questions == ['Delete "film" for good?', "Delete for good everything in the trash (items: 2)?"]
    assert sorted(item.name for item in library_store().load().items()) == ["", "kept"]


@pytest.mark.parametrize(
    "view",
    [
        lambda ids: trash.open_trashed(REQUEST, ids["film"]),
        lambda ids: trash.purge(REQUEST, ids["film"]),
        lambda ids: trash.restore_many(REQUEST),
        lambda ids: trash.empty(REQUEST),
    ],
)
def test_cancel_changes_nothing(kodi: FakeKodi, ids: dict[str, str], view: Callable[[dict[str, str]], None]) -> None:
    """Every question can be cancelled."""
    kodi.choices.append(-1)
    kodi.confirms.append(False)
    kodi.multiple_choices.append(None)

    view(ids)

    assert trashed() == ["folder", "inside", "film"]
    assert kodi.builtins == []


def test_an_item_out_of_the_trash_cannot_be_purged(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """An old page of the trash must not delete a restored item."""
    with pytest.raises(AddonError) as caught:
        trash.purge(REQUEST, ids["kept"])

    assert caught.value.code is ErrorCode.ITEM_NOT_FOUND


def test_purge_expired_removes_only_what_is_older_than_30_days(kodi: FakeKodi, ids: dict[str, str]) -> None:
    """An item without a date is never too old."""
    with library_store().edit() as library:
        age(library, ids["film"], days=30.1)
        age(library, ids["inside"], days=29.9)
        age(library, ids["folder"], days=None)

    trash.purge_expired()

    assert trashed() == ["inside", "folder"]
    assert kodi.log == ["Old items removed from the trash: 1"]


def test_purge_expired_with_a_busy_library_is_only_logged(
    kodi: FakeKodi, ids: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nobody asked for it, so nothing is shown."""
    with library_store().edit() as library:
        age(library, ids["film"], days=31)
    folder = addon.profile_dir()
    monkeypatch.setattr(trash, "library_store", lambda: LibraryStore(folder, kodi.log.append, 0))

    with exclusive_lock(folder / LOCK_FILE, 1):
        trash.purge_expired()

    assert "film" in trashed()
    assert kodi.log[0].startswith("The trash was not cleaned: library_busy")
    assert kodi.notifications == []


@pytest.fixture
def images(kodi: FakeKodi, ids: dict[str, str]) -> dict[str, str]:
    """Store old images, used by "kept", by "film" in the trash and by nobody; return the references by name."""
    store = image_store()
    images = {name: store.add(name.encode(), "png") for name in ("kept", "film", "unused")}
    with library_store().edit() as library:
        library.update(ids["kept"], icon=images["kept"])
        library._items[ids["film"]] = replace(library._items[ids["film"]], fanart=images["film"])
    for reference in images.values():
        os.utime(store.resolve(reference), (1, 1))
    return images


def stored(images: dict[str, str]) -> list[str]:
    """Return the names of the images still stored."""
    return [name for name, reference in images.items() if image_store().contains(reference)]


def test_delete_unused_images(kodi: FakeKodi, images: dict[str, str]) -> None:
    """Those of the trash stay, because its items can be restored."""
    trash.delete_unused_images()
    trash.delete_unused_images()

    assert stored(images) == ["kept", "film"]
    assert kodi.log == ["Unused images deleted: 1"]


@pytest.mark.parametrize("problem", ["lost", "stuck"])
def test_delete_unused_images_deletes_nothing_when_in_doubt(
    kodi: FakeKodi, images: dict[str, str], monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    """The library file was lost, or a file cannot be deleted."""

    def fail(*args: object) -> int:
        raise OSError("in use")

    if problem == "lost":
        (addon.profile_dir() / LIBRARY_FILE).unlink()
    else:
        monkeypatch.setattr(ImageStore, "clean", fail)
    trash.delete_unused_images()

    assert stored(images) == ["kept", "film", "unused"]
    assert kodi.log == ([] if problem == "lost" else ["The unused images were not deleted: in use"])
