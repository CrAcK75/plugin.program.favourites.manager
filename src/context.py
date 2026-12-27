"""Entry point of the context menu item of Kodi."""

from __future__ import annotations

import sys

import xbmcgui

from resources.lib.favmanager.main import run_context

run_context(sys.listitem, xbmcgui.getCurrentWindowId())  # pyright: ignore[reportAttributeAccessIssue]
