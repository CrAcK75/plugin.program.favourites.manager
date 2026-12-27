"""Plugin URLs of the addon: matching of the requested one and building of the others."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

from resources.lib.favmanager.kodi import addon

NO_HANDLE = -1


@dataclass(frozen=True)
class Request:
    """One invocation of the plugin.

    ``handle`` is the Kodi directory handle, ``NO_HANDLE`` when Kodi runs the URL as a script and expects no answer.
    """

    path: str
    handle: int = NO_HANDLE
    query: Mapping[str, str] = field(default_factory=dict)


# A view receives the request, then the segments captured by the pattern of its route.
View = Callable[..., None]


def parse_request(arguments: list[str]) -> Request:
    """Read the arguments that Kodi gives to a plugin.

    Args:
        arguments: ``sys.argv``: the URL without the query, the handle and the query with its question mark.

    Returns:
        The request.
    """
    path = unquote(urlsplit(arguments[0]).path) or "/"
    query = dict(parse_qsl(arguments[2].lstrip("?"), keep_blank_values=True))
    return Request(path, int(arguments[1]), query)


def url_for(path: str, **query: str) -> str:
    """Build a URL of this plugin.

    Args:
        path: Path of the route, for example ``/folder/root``.
        query: Query parameters.

    Returns:
        The ``plugin://`` URL.
    """
    return addon.BASE_URL + quote(path) + (f"?{urlencode(query)}" if query else "")


class Router:
    """Table of the routes of the plugin."""

    def __init__(self) -> None:
        self._routes: list[tuple[re.Pattern[str], View]] = []

    def add(self, pattern: str, view: View) -> None:
        """Register a route.

        Args:
            pattern: Path with ``<name>`` in place of the variable segments, for example ``/folder/<item_id>``.
            view: Function called with the request and the variable segments as keyword arguments.
        """
        expression = re.sub(r"<(\w+)>", r"(?P<\1>[^/]+)", pattern)
        self._routes.append((re.compile(expression), view))

    def dispatch(self, request: Request) -> bool:
        """Call the view of the first route that matches the request.

        Args:
            request: The request.

        Returns:
            False when no route matches.
        """
        path = request.path.rstrip("/") or "/"
        for expression, view in self._routes:
            match = expression.fullmatch(path)
            if match:
                view(request, **match.groupdict())
                return True
        return False
