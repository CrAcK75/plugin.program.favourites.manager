"""Reading of JSON texts, the same in every interpreter of Kodi."""

from __future__ import annotations

import json


def parse_json(text: str) -> object:
    """Decode a JSON text.

    Kodi runs each script in its own sub-interpreter. In Python 3.8, embedded by Kodi 21, the C code of ``json`` keeps
    the ``JSONDecodeError`` class of the first interpreter that found an invalid text. When that interpreter is closed
    the class no longer finds ``ValueError``, and every other invalid text gives a ``NameError``.

    Args:
        text: The JSON text.

    Returns:
        The decoded value.

    Raises:
        ValueError: If the text is not valid JSON or has too many levels.
    """
    try:
        return json.loads(text)
    except NameError as error:
        raise ValueError("invalid JSON, unknown position") from error
    except RecursionError as error:
        raise ValueError("too many levels") from error
