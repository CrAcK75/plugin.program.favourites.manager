"""Table of the routes and the only place that shows the expected failures."""

from __future__ import annotations

from typing import Callable

import xbmc
import xbmcplugin

from resources.lib.favmanager.core.errors import AddonError
from resources.lib.favmanager.features import appearance, browse, manage, open_item
from resources.lib.favmanager.kodi import addon, dialogs
from resources.lib.favmanager.kodi.library_access import error_text
from resources.lib.favmanager.kodi.router import NO_HANDLE, Router, parse_request


def build_router() -> Router:
    """Return the router with every route of the addon."""
    router = Router()
    router.add("/", browse.show_root)
    router.add("/folder/<item_id>", browse.show_folder)
    router.add("/open/<item_id>", open_item.open_favourite)
    router.add("/settings", browse.show_settings)
    router.add("/new/<item_id>", manage.new_folder)
    router.add("/rename/<item_id>", manage.rename)
    router.add("/move/<item_id>", manage.move)
    router.add("/copy/<item_id>", manage.copy)
    router.add("/up/<item_id>", manage.move_up)
    router.add("/down/<item_id>", manage.move_down)
    router.add("/position/<item_id>", manage.change_position)
    router.add("/sort/<item_id>", manage.change_sort)
    router.add("/delete/<item_id>", manage.delete)
    router.add("/appearance/<item_id>", appearance.change_appearance)
    return router


def guarded(action: Callable[[], None]) -> bool:
    """Run an action, showing its expected failure.

    Args:
        action: What to run.

    Returns:
        False if the action failed.
    """
    try:
        action()
    except AddonError as error:
        addon.log("%s", error, level=xbmc.LOGWARNING)
        dialogs.notify(error_text(error), error=True)
        return False
    return True


def run(arguments: list[str]) -> None:
    """Serve one invocation of the plugin.

    Args:
        arguments: ``sys.argv``.
    """
    request = parse_request(arguments)
    matched: list[bool] = []
    succeeded = guarded(lambda: matched.append(build_router().dispatch(request)))
    if succeeded and not matched[0]:
        addon.log("Unknown route %s", request.path)
        succeeded = False
    if not succeeded and request.handle != NO_HANDLE:
        xbmcplugin.endOfDirectory(request.handle, succeeded=False)
