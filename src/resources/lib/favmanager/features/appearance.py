"""Change of the icon, background, colour and description of an item."""

from __future__ import annotations

import re

from resources.lib.favmanager.features import manage
from resources.lib.favmanager.kodi import addon, dialogs, strings
from resources.lib.favmanager.kodi.images import stored_image
from resources.lib.favmanager.kodi.library_access import library_store
from resources.lib.favmanager.kodi.router import Request

_FIELDS = (
    (strings.ICON, "icon"),
    (strings.BACKGROUND, "fanart"),
    (strings.COLOUR, "colour"),
    (strings.DESCRIPTION, "description"),
)
_COLOUR = re.compile(r"[0-9a-f]{8}")


def change_appearance(request: Request, item_id: str) -> None:
    """Ask which value to change and save the answer.

    Args:
        request: The request.
        item_id: Id of the item.
    """
    item = library_store().load().get(item_id)
    labels = [addon.get_string(label) for label, _ in _FIELDS]
    index = dialogs.choose(addon.get_string(strings.CHANGE_APPEARANCE), labels)
    if index < 0:
        return
    field = _FIELDS[index][1]
    current = getattr(item, field)
    value = _ask_value(field, labels[index], current)
    if value is None or value == current:
        return
    with library_store().edit() as library:
        library.update(item_id, **{field: value})
    manage.refresh()


def _ask_value(field: str, heading: str, current: str) -> str | None:
    """Ask for the new value of a field.

    Args:
        field: Name of the field.
        heading: Localized name of the field.
        current: Value of the field.

    Returns:
        The new value, empty to remove it, or None when cancelled.
    """
    if current:
        actions = [addon.get_string(strings.CHOOSE_NEW_VALUE), addon.get_string(strings.REMOVE_VALUE)]
        action = dialogs.choose(heading, actions)
        if action < 0:
            return None
        if action == 1:
            return ""
    if field == "colour":
        colour = dialogs.choose_colour(heading, current)
        return colour if _COLOUR.fullmatch(colour) else None
    if field == "description":
        return dialogs.ask_text(heading, current) or None
    path = dialogs.choose_image(heading)
    return stored_image(path) if path else None
