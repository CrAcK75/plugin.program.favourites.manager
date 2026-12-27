"""Kodi built-in commands of the favourites, such as ``ActivateWindow(10025,"plugin://...",return)``."""

from __future__ import annotations

from urllib.parse import unquote_plus

FAVOURITES_PROTOCOL = "favourites://"
# Position of the parameter with the path opened by the command; every other command has it first.
TARGET_INDEXES = {"activatewindow": 1, "replacewindow": 1}


def quote(value: str) -> str:
    """Quote a parameter of a built-in command.

    Args:
        value: The plain value.

    Returns:
        The value between double quotes, with quotes and backslashes escaped.
    """
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def split_command(command: str) -> tuple[str, list[str]]:
    """Split a built-in command into its name and its plain parameters.

    Commas and parentheses inside double quotes, and commas inside nested parentheses, belong to the parameter.

    Args:
        command: The command, for example ``PlayMedia("a, b.mkv")``.

    Returns:
        The tuple (name, parameters) with the parameters unquoted and unescaped.
    """
    start, end = command.find("("), command.rfind(")")
    if start < 0 or end < start:
        return command.strip(), []
    parameters: list[str] = []
    current = ""
    quoted = False
    depth = 0
    characters = iter(command[start + 1 : end])
    for character in characters:
        if character == "\\":
            following = next(characters, "")
            current += character + following
            continue
        if character == '"':
            quoted = not quoted
        elif not quoted:
            if character == "," and depth == 0:
                parameters.append(_plain(current))
                current = ""
                continue
            depth += {"(": 1, ")": -1}.get(character, 0)
        current += character
    if current.strip() or parameters:
        parameters.append(_plain(current))
    return command[:start].strip(), parameters


def _plain(raw: str) -> str:
    """Remove the quotes and the escapes of a raw parameter.

    Args:
        raw: The parameter as written in the command.

    Returns:
        The plain value.
    """
    text = raw.strip()
    if len(text) > 1 and text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    plain = ""
    characters = iter(text)
    for character in characters:
        if character == "\\":
            following = next(characters, "")
            plain += following if following in ('"', "\\") else character + following
        else:
            plain += character
    return plain


def command_target(command: str) -> str:
    """Return the path, URL or id opened by a command.

    Args:
        command: The built-in command.

    Returns:
        The target, empty when the command has none.
    """
    name, parameters = split_command(command)
    index = TARGET_INDEXES.get(name.lower(), 0)
    return parameters[index] if index < len(parameters) else ""


def decode_favourites_url(url: str) -> str:
    """Return the command held by the ``favourites://`` URL of an item of the Kodi favourites window.

    Args:
        url: The URL of the item.

    Returns:
        The built-in command.
    """
    return unquote_plus(url[len(FAVOURITES_PROTOCOL) :].rstrip("/"))
