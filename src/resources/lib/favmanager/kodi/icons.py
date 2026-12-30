"""Icons of the addon, used where the user has not chosen an image."""

from __future__ import annotations

from resources.lib.favmanager.kodi.addon import ADDON_ID

_FOLDER = f"special://home/addons/{ADDON_ID}/resources/images"

FOLDER = f"{_FOLDER}/folder.png"
FAVOURITE = f"{_FOLDER}/favourite.png"
ADDON = f"{_FOLDER}/addon.png"
NEW_FOLDER = f"{_FOLDER}/new-folder.png"
CHOOSE = f"{_FOLDER}/choose.png"
KODI_FAVOURITES = f"{_FOLDER}/kodi-favourites.png"
TRASH = f"{_FOLDER}/trash.png"
SYNC = f"{_FOLDER}/sync.png"
SETTINGS = f"{_FOLDER}/settings.png"

# Marks of the folders with subfolders in the full screen interface
CLOSED = f"{_FOLDER}/closed.png"
OPENED = f"{_FOLDER}/opened.png"
