"""The folder on the network where an addon keeps the images of its favourites, as the addon declares it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.formats.kodi_command import PLUGIN_PROTOCOL, command_addon, command_target

TARGETS = "targets"
FOLDER = "folder"
MAX_TEXT = 8192
MAX_TARGETS = 20
_NETWORK_SCHEMES = ("http", "https")


@dataclass(frozen=True)
class ImageFolder:
    """Where the images of some favourites are now.

    ``targets`` are the beginnings of the ``plugin://`` URLs that the favourites open, ``url`` is the folder with its final slash.
    """

    targets: tuple[str, ...]
    url: str

    def concerns(self, command: str) -> bool:
        """Tell whether a favourite is one of those declared by the addon.

        Args:
            command: The command of the favourite.
        """
        return command_target(command).startswith(self.targets)

    def current_image(self, image: str) -> str:
        """Return the address of an image in this folder.

        Args:
            image: The image of a favourite.

        Returns:
            The new address. The image itself when it is not on the network or is in a folder with another path: the addon did not give it.
        """
        folder, _, name = image.partition("?")[0].rpartition("/")
        if not name or not _is_network_folder(f"{folder}/") or urlsplit(f"{folder}/").path != urlsplit(self.url).path:
            return image
        return self.url + image[len(folder) + 1 :]


def parse_image_folder(query: Mapping[str, str]) -> ImageFolder | None:
    """Read the declaration of an addon.

    Args:
        query: The parameters of the request: ``targets``, a JSON list of the beginnings of ``plugin://`` URLs, each one with its
            final slash, and ``folder``, the ``http`` or ``https`` address of the folder with its final slash.

    Returns:
        The declaration, None when a part of it is not valid.
    """
    text, url = query.get(TARGETS, ""), query.get(FOLDER, "")
    if len(text) > MAX_TEXT or not url.endswith("/") or not _is_network_folder(url):
        return None
    try:
        targets = parse_json(text)
    except ValueError:
        return None
    if not isinstance(targets, list) or not 0 < len(targets) <= MAX_TARGETS or not all(map(_is_target, targets)):
        return None
    return ImageFolder(tuple(targets), url)


def _is_target(value: object) -> bool:
    """Tell whether a value is the beginning of the URLs of an addon."""
    return isinstance(value, str) and value.startswith(PLUGIN_PROTOCOL) and value.endswith("/") and bool(command_addon(f"RunPlugin({value})"))


def _is_network_folder(url: str) -> bool:
    """Tell whether an address is that of a folder on the network, without parameters."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in _NETWORK_SCHEMES and bool(parts.netloc) and not parts.query and not parts.fragment
