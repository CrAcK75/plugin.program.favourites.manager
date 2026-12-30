"""Addition of any Kodi item to the library."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import unquote

import xbmcgui

from resources.lib.favmanager.features.folder_picker import Place, choose_folder, choose_in_section
from resources.lib.favmanager.features.sections import section_look, section_name
from resources.lib.favmanager.formats import kodi_command
from resources.lib.favmanager.formats.proposed_folders import PROPERTY, ProposedFolder, parse_proposed_folders
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.video_info import NO_VIDEO, VideoInfo, read_video_info
from resources.lib.favmanager.model.item import ROOT_ID, Item, MediaKind
from resources.lib.favmanager.model.library import Library
from resources.lib.favmanager.model.section import section_id

# Property with which an addon names the image of the favourite, when the thumbnail of its item is only an icon
IMAGE_PROPERTY = "favourites.image"
PICTURE_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff")
MEDIA_WINDOWS = frozenset({10001, 10002, 10025, 10040, 10502, 10821, *range(10700, 10712)})
VIDEO_WINDOW = 10025
WINDOWS_BY_PREFIX = (("musicdb://", 10502), ("library://music", 10502), ("addons://", 10040), ("picturedb://", 10002))


@dataclass(frozen=True)
class Candidate:
    """A Kodi item that can become a favourite, with what Kodi knows of it and the folders proposed by its addon."""

    name: str
    command: str
    icon: str = ""
    fanart: str = ""
    video: VideoInfo = NO_VIDEO
    folders: tuple[ProposedFolder, ...] = ()


def candidate_from_item(item: xbmcgui.ListItem, window_id: int) -> Candidate | None:
    """Turn a list item into a candidate favourite.

    Args:
        item: The chosen item.
        window_id: Id of the window that shows it.

    Returns:
        The candidate, or None when the item cannot be added.
    """
    command = _command(item, window_id)
    if command is None:
        return None
    name = item.getLabel().strip() or kodi_command.command_target(command)
    video = read_video_info(item) if _is_video(item.getPath(), window_id) else NO_VIDEO
    art = ("thumb", "icon", "poster") if video.media is MediaKind.OTHER else ("poster", "thumb", "icon")
    images = (item.getProperty(IMAGE_PROPERTY), *(item.getArt(key) for key in art))
    icon = next((image for image in map(_reusable_image, images) if image), "")
    return Candidate(name, command, icon, _reusable_image(item.getArt("fanart")), video, _proposed_folders(item))


def add_candidate(candidate: Candidate) -> bool:
    """Ask where to put a candidate and add it there.

    What comes from an addon goes into its section or into a folder below it, everything else into any folder. Folders
    are created only together with the favourite, so nothing remains when the user cancels. A favourite already in the
    folder receives the kind, the year and the description that it does not have.

    Args:
        candidate: The favourite to add.

    Returns:
        False when cancelled, True when it is in the folder.
    """
    store = library_store()
    origin = kodi_command.command_addon(candidate.command)
    section = section_id(origin) if origin and origin != addon.ADDON_ID else ""
    if section:
        place = choose_in_section(store.load(), section, section_name(origin), candidate.folders)
    else:
        folder_id = choose_folder(store)
        place = Place(folder_id, "") if folder_id else None
    if place is None:
        return False
    current = store.load()
    is_new_section = _is_inside(current, place, section) and not current.contains(section)
    look = section_look(origin) if is_new_section else ("", "")
    with store.edit() as library:
        folder = _ready_folder(library, place, section, look)
        present = library.find_command(folder.id, candidate.command)
        stored = present or library.add_favourite(folder.id, candidate.name, candidate.command, candidate.icon, candidate.fanart)
        library.update(stored.id, hidden=False, **_missing_details(stored, candidate.video))
    name = addon.ADDON_NAME if folder.id == ROOT_ID else folder.name
    message = strings.ADDED_TO if present is None or present.hidden else strings.ALREADY_IN_FOLDER
    dialogs.notify(addon.get_string(message).format(name))
    return True


def add_from_context(item: xbmcgui.ListItem, window_id: int) -> None:
    """Add the item of the context menu.

    Args:
        item: The chosen item.
        window_id: Id of the window that shows it.
    """
    candidate = candidate_from_item(item, window_id)
    if candidate is None:
        dialogs.notify(addon.get_string(strings.CANNOT_BE_ADDED), error=True)
        return
    add_candidate(candidate)


def _proposed_folders(item: xbmcgui.ListItem) -> tuple[ProposedFolder, ...]:
    """Return the folders that the addon of an item proposes, none when it proposes nothing valid."""
    text = item.getProperty(PROPERTY)
    folders = parse_proposed_folders(text)
    if text and not folders:
        addon.log("No valid folder in the property %s of the item", PROPERTY)
    return folders


def _is_video(path: str, window_id: int) -> bool:
    """Tell whether an item can have video information: its tag cannot be read without creating it."""
    if window_id == VIDEO_WINDOW:
        return True
    return window_id not in MEDIA_WINDOWS and path.startswith(("plugin://", "videodb://"))


def _missing_details(item: Item, video: VideoInfo) -> dict[str, object]:
    """Return the fields of a favourite that are empty, with what is known of its video."""
    known: dict[str, object] = {"year": item.year or video.year, "description": item.description or video.plot}
    return {**known, "media": video.media} if item.media is MediaKind.OTHER else known


def _is_inside(library: Library, place: Place, section: str) -> bool:
    """Tell whether a place is a section or is below it."""
    folder_id = place.parent or place.folder_id
    if folder_id == section:
        return True
    return library.contains(folder_id) and any(folder.id == section for folder in library.chain(folder_id))


def _ready_folder(library: Library, place: Place, section: str, look: tuple[str, str]) -> Item:
    """Return the folder of a place, creating what is missing.

    Args:
        library: The library to change.
        place: The chosen place.
        section: Id of the section of the addon, empty when there is none.
        look: Name and icon of the section, used only to create it.

    Returns:
        The stored folder.
    """
    if _is_inside(library, place, section):
        library.ensure_folder(section, *look)
    if not place.parent:
        return library.get(place.folder_id)
    if place.folder_id:
        return library.ensure_folder(place.folder_id, place.label, parent=place.parent)
    return library.add_folder(place.parent, place.label)


def _command(item: xbmcgui.ListItem, window_id: int) -> str | None:  # noqa: PLR0911 - one return per rule
    """Return the built-in command that opens an item, or None."""
    path = item.getPath()
    if not path:
        return None
    if path.startswith(kodi_command.FAVOURITES_PROTOCOL):
        return kodi_command.decode_favourites_url(path)
    if item.isFolder():
        return f"ActivateWindow({_window(path, window_id)},{kodi_command.quote(path)},return)"
    last = path.rstrip("/").rsplit("/", 1)[-1]
    if path.startswith("script://"):
        return f"RunScript({kodi_command.quote(path[len('script://') :].rstrip('/'))})"
    if path.startswith("addons://"):
        return f"RunAddon({kodi_command.quote(last)})" if "." in last else None
    if path.startswith("androidapp://"):
        return f"StartAndroidActivity({kodi_command.quote(last)})"
    if path.startswith("videodb://"):
        return _play(item.getVideoInfoTag().getFilenameAndPath() or path)
    if path.startswith("musicdb://"):
        return _play(item.getMusicInfoTag().getURL() or path)
    if path.lower().endswith(PICTURE_SUFFIXES):
        return f"ShowPicture({kodi_command.quote(path)})"
    return _play(path)


def _play(path: str) -> str:
    """Return the command that plays a path."""
    return f"PlayMedia({kodi_command.quote(path)})"


def _window(path: str, window_id: int) -> int:
    """Return the window that can show a folder."""
    if window_id in MEDIA_WINDOWS:
        return window_id
    return next((window for prefix, window in WINDOWS_BY_PREFIX if path.startswith(prefix)), VIDEO_WINDOW)


def _reusable_image(value: str) -> str:
    """Return an image of an item without the ``image://`` wrapper, empty when it cannot be reused."""
    if not value.startswith("image://"):
        return value
    inner = unquote(value[len("image://") :].rstrip("/"))
    scheme, separator, _ = inner.partition("://")
    return "" if separator and "@" in scheme else inner
