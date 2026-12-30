"""Tests of the folder pages."""

from __future__ import annotations

from conftest import FakeKodi
from resources.lib.favmanager.features import browse
from resources.lib.favmanager.kodi import icons
from resources.lib.favmanager.kodi.library_access import image_store, library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.item import ROOT_ID, ContentMode, MediaKind, SortMode

BASE = "plugin://plugin.program.favourites.manager"
WIDGET = "Window.IsActive(home)"


def fill() -> tuple[str, str]:
    """Create a folder and a favourite in the root and return their ids."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "Folder")
        favourite = library.add_favourite(ROOT_ID, "Film", 'PlayMedia("x.mkv")')
    return folder.id, favourite.id


def show(item_id: str = ROOT_ID) -> None:
    """Show a folder with a handle."""
    browse.show_folder(Request(f"/folder/{item_id}", 1), item_id)


def test_root_lists_items_in_order_with_urls_and_default_icons(kodi: FakeKodi) -> None:
    """Folders and favourites have their URL, kind and icon, followed by the commands."""
    folder_id, favourite_id = fill()

    browse.show_root(Request("/", 1))

    folder, favourite = kodi.entries[:2]
    assert (folder.url, folder.is_folder) == (f"{BASE}/folder/{folder_id}", True)
    assert (favourite.url, favourite.is_folder) == (f"{BASE}/open/{favourite_id}", False)
    assert folder.item.art["icon"] == icons.FOLDER
    assert favourite.item.art["thumb"] == icons.FAVOURITE
    assert kodi.labels() == [
        "Folder",
        "Film",
        "New folder...",
        "Choose what to show...",
        "Kodi favourites",
        "Settings",
    ]
    assert [entry.url for entry in kodi.entries[2:]] == [
        f"{BASE}/new/root",
        f"{BASE}/choose/root",
        f"{BASE}/kodi",
        f"{BASE}/settings",
    ]
    assert [entry.item.art["icon"] for entry in kodi.entries[2:]] == [
        icons.NEW_FOLDER,
        icons.CHOOSE,
        icons.KODI_FAVOURITES,
        icons.SETTINGS,
    ]
    assert kodi.ended == [(1, True)]


def test_colour_and_stored_image_are_applied(kodi: FakeKodi) -> None:
    """The label is coloured and the image reference becomes a path."""
    reference = image_store().add(b"data", "png")
    with library_store().edit() as library:
        item = library.add_favourite(ROOT_ID, "Film", "cmd", icon=reference, fanart="special://x.jpg")
        library.update(item.id, colour="ff00ff00")

    show()

    art = kodi.entries[0].item.art
    assert kodi.entries[0].item.label == "[COLOR ff00ff00]Film[/COLOR]"
    assert art["icon"] == image_store().resolve(reference)
    assert art["fanart"] == "special://x.jpg"


def test_subfolder_shows_only_the_new_folder_command(kodi: FakeKodi) -> None:
    """Kodi favourites and settings belong to the root."""
    folder_id, _ = fill()

    show(folder_id)

    assert kodi.labels() == ["New folder..."]
    assert kodi.entries[0].item.menu == [("Change sort order...", f"RunPlugin({BASE}/sort/{folder_id})"), ("Content type...", f"RunPlugin({BASE}/content/{folder_id})")]


def test_commands_are_hidden_in_widgets_and_by_the_setting(kodi: FakeKodi) -> None:
    """Widgets and users without commands see only their items."""
    fill()
    kodi.true_conditions.add(WIDGET)
    show()
    assert kodi.labels() == ["Folder", "Film"]

    kodi.true_conditions.clear()
    kodi.entries.clear()
    kodi.show_commands = False
    show()
    assert kodi.labels() == ["Folder", "Film"]


def test_sync_now_is_in_the_root_when_the_synchronization_is_on(kodi: FakeKodi) -> None:
    """Who does not use it never sees it."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "f")
    browse.show_root(Request("/", 1))
    assert "Synchronize now" not in kodi.labels()

    kodi.sync_enabled = True
    kodi.entries.clear()
    browse.show_root(Request("/", 1))
    entry = next(entry for entry in kodi.entries if entry.item.label == "Synchronize now")
    assert (entry.url, entry.is_folder, entry.item.art["icon"]) == (f"{BASE}/sync", False, icons.SYNC)

    kodi.entries.clear()
    browse.show_folder(Request("/", 1), folder.id)
    assert "Synchronize now" not in kodi.labels()


def test_delete_many_acts_on_the_folder_of_the_item(kodi: FakeKodi) -> None:
    """The last entry of the menu lists the siblings."""
    fill()

    show()

    assert kodi.entries[1].item.menu[-1] == ("Delete several...", f"RunPlugin({BASE}/delete-many/root)")


def menu_routes(kodi: FakeKodi, index: int) -> list[str]:
    """Return the routes of the context menu of an entry."""
    return [command.split(BASE)[1].split("/")[1] for _, command in kodi.entries[index].item.menu]


def test_item_menus_follow_the_kind_and_the_sort_order(kodi: FakeKodi) -> None:
    """Moving is offered only in manual order and sorting only for folders."""
    fill()

    show()

    assert menu_routes(kodi, 0) == [
        "rename",
        "move",
        "copy",
        "up",
        "down",
        "position",
        "appearance",
        "sort",
        "content",
        "choose",
        "hide",
        "delete",
        "delete-many",
    ]
    assert menu_routes(kodi, 1) == [
        "rename",
        "move",
        "copy",
        "up",
        "down",
        "position",
        "appearance",
        "hide",
        "delete",
        "delete-many",
    ]

    with library_store().edit() as library:
        library.update(ROOT_ID, sort=SortMode.NAME)
    kodi.entries.clear()
    show()

    assert menu_routes(kodi, 1) == ["rename", "move", "copy", "appearance", "hide", "delete", "delete-many"]
    assert kodi.entries[0].item.menu[0][0] == "Rename..."


def test_description_of_a_favourite_in_a_widget_has_no_plot(kodi: FakeKodi) -> None:
    """The video tag is set only outside widgets or for folders."""
    with library_store().edit() as library:
        folder = library.add_folder(ROOT_ID, "Folder")
        favourite = library.add_favourite(ROOT_ID, "Film", "cmd")
        library.update(folder.id, description="about folder")
        library.update(favourite.id, description="about film")
    kodi.true_conditions.add(WIDGET)

    show()

    folder_item, film_item = (entry.item for entry in kodi.entries)
    assert folder_item.video.plot == "about folder"
    assert film_item.video.plot == ""
    assert film_item.properties["description"] == "about film"


POSTER = "https://h/poster.jpg"


def add_title(media: MediaKind, icon: str = POSTER, **values: object) -> str:
    """Add a film, a series or another favourite to the root and return its id."""
    with library_store().edit() as library:
        item = library.add_favourite(ROOT_ID, "Title", f"cmd-{len(library.items())}", icon)
        library.update(item.id, media=media, **values)
    return item.id


def test_page_of_films_has_its_content_and_the_full_card(kodi: FakeKodi) -> None:
    """The views with the posters need the content of the page and the poster of each film."""
    add_title(MediaKind.MOVIE, year=1999, description="Plot")

    show()

    item = kodi.entries[0].item
    assert kodi.contents == ["movies"]
    assert (item.video.media_type, item.video.title, item.video.year, item.video.plot) == ("movie", "Title", 1999, "Plot")
    assert item.art["poster"] == item.art["thumb"] == POSTER
    assert "WatchedEpisodes" not in item.properties
    assert not any(entry.item.has_video or "poster" in entry.item.art for entry in kodi.entries[1:])


def test_a_series_is_not_marked_as_watched(kodi: FakeKodi) -> None:
    """Without the property Estuary finds equal two numbers that are both missing."""
    add_title(MediaKind.SERIES)

    show()

    assert kodi.contents == ["tvshows"]
    assert kodi.entries[0].item.video.media_type == "tvshow"
    assert kodi.entries[0].item.properties["WatchedEpisodes"]


def test_an_icon_is_not_given_as_poster(kodi: FakeKodi) -> None:
    """The skins write the name of the titles without a poster."""
    add_title(MediaKind.MOVIE, "special://home/addons/plugin.video.x/resources/images/movie.png")

    show()

    assert "poster" not in kodi.entries[0].item.art


def test_a_widget_is_a_plain_list_with_the_posters(kodi: FakeKodi) -> None:
    """A favourite of a widget never has a video tag, or Kodi would treat it as a video."""
    add_title(MediaKind.MOVIE, year=1999, description="Plot")
    kodi.true_conditions.add(WIDGET)

    show()

    assert kodi.contents == []
    assert not kodi.entries[0].item.has_video
    assert kodi.entries[0].item.art["poster"] == POSTER


def test_content_chosen_by_the_user_completes_the_old_favourites(kodi: FakeKodi) -> None:
    """The favourites saved without their kind take it from the folder; in a mixed one only their image is a poster."""
    add_title(MediaKind.OTHER)
    seen = []
    for mode in ContentMode:
        with library_store().edit() as library:
            library.update(ROOT_ID, content=mode)
        kodi.entries.clear()
        show()
        item = kodi.entries[0].item
        seen.append((item.video.media_type, item.art.get("poster", "")))

    assert kodi.contents == ["movies", "tvshows", "videos"]
    assert seen == [("", ""), ("movie", POSTER), ("tvshow", POSTER), ("", POSTER)]
