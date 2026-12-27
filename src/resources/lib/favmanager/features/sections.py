"""The section of an addon: its page and its look when it is created."""

from __future__ import annotations

from resources.lib.favmanager.core.errors import AddonError, ErrorCode
from resources.lib.favmanager.features import browse
from resources.lib.favmanager.formats.kodi_command import ADDON_ID_PATTERN
from resources.lib.favmanager.kodi import addon, icons, listing
from resources.lib.favmanager.kodi.images import copied_image
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request
from resources.lib.favmanager.model.section import name_from_id, section_id


def show_section(request: Request, addon_id: str) -> None:
    """Show the section of an addon, empty when it does not exist or is in the trash. Other addons open this page.

    Args:
        request: The request.
        addon_id: Id of the addon.

    Raises:
        AddonError: ``ITEM_NOT_FOUND`` if the text is not the id of an addon.
    """
    if not ADDON_ID_PATTERN.fullmatch(addon_id):
        raise AddonError(ErrorCode.ITEM_NOT_FOUND, addon_id)
    library = library_store().load()
    item_id = section_id(addon_id)
    if library.contains(item_id) and not library.is_trashed(item_id):
        browse.show_folder(request, item_id)
        return
    listing.show(request.handle, section_name(addon_id), [])


def section_name(addon_id: str) -> str:
    """Return the name of a new section, made from the id when the addon is not installed."""
    installed = addon.installed_addon(addon_id)
    return installed[0] if installed else name_from_id(addon_id)


def section_look(addon_id: str) -> tuple[str, str]:
    """Return the name and the icon of a new section.

    The icon is copied into the image store, so the other devices see it even without the addon.

    Args:
        addon_id: Id of the addon.

    Returns:
        The tuple (name, icon), made from the id and with a standard icon when the addon is not installed.
    """
    installed = addon.installed_addon(addon_id)
    if installed is None:
        return name_from_id(addon_id), icons.ADDON
    name, icon = installed
    try:
        return name, copied_image(icon)
    except AddonError as error:
        addon.log("Icon of %s not copied: %s", addon_id, error)
        return name, icons.ADDON
