"""Commands written by Super Favourites, the addon whose data can be imported."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote_plus, urlsplit

from resources.lib.favmanager.formats import kodi_command

LEGACY_ADDON_ID = "plugin.program.super.favourites"
LEGACY_FOLDER_MODE = "400"
# The options are appended to the URL of the command: "?sf_options=<encoded pairs>_options_sf".
OPTIONS_PATTERN = re.compile(r"([?&])sf_options=(.*?)_options_sf(&?)", re.DOTALL)


@dataclass(frozen=True)
class LegacyCommand:
    """A command without the options of the old addon, plus the options that are imported."""

    command: str
    fanart: str = ""
    description: str = ""


def parse_legacy_command(command: str) -> LegacyCommand:
    """Separate a command from the options appended to its URL.

    Args:
        command: The command read from an old ``favourites.xml``.

    Returns:
        The clean command and its options.
    """
    match = OPTIONS_PATTERN.search(command)
    if not match:
        return LegacyCommand(command)
    options = {}
    for pair in unquote_plus(match.group(2)).split("&"):
        key, _, value = pair.partition("=")
        options[key] = value
    # "?options&rest" becomes "?rest", "&options&rest" becomes "&rest", options at the end disappear.
    clean = OPTIONS_PATTERN.sub(lambda found: found.group(1) if found.group(3) else "", command)
    return LegacyCommand(clean, options.get("fanart", ""), unquote_plus(options.get("desc", "")))


def points_to_legacy_addon(command: str) -> bool:
    """Tell whether a command needs the old addon.

    Args:
        command: The clean command.

    Returns:
        True when the command opens or runs the old addon.
    """
    return LEGACY_ADDON_ID in command


def legacy_folder_path(command: str) -> str:
    """Return the disk folder opened by a link to a folder of the old addon.

    Args:
        command: The clean command.

    Returns:
        The folder path, empty when the command is not such a link.
    """
    target = urlsplit(kodi_command.command_target(command))
    if target.scheme != "plugin" or target.netloc != LEGACY_ADDON_ID:
        return ""
    query = parse_qs(target.query)
    if query.get("mode") != [LEGACY_FOLDER_MODE]:
        return ""
    return query.get("path", [""])[0]
