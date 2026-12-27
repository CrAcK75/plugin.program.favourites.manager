"""Position keys: strings whose alphabetical order is the manual order of the items of a folder.

A new key always fits between two others, so moving an item changes only that item. This keeps the changes of different
devices independent when the libraries are synchronized. A key never ends with the lowest digit, otherwise no key would
fit before it.
"""

from __future__ import annotations

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)


def key_between(low: str, high: str) -> str:
    """Return a key strictly between two keys.

    Args:
        low: Lower key, empty for the start of the folder.
        high: Upper key, empty for the end of the folder.

    Returns:
        The new key.

    Raises:
        ValueError: If ``low`` does not come before ``high``.
    """
    if high and low >= high:
        raise ValueError(f"No position between {low!r} and {high!r}")
    if not high:
        return _key_after(low)
    prefix = ""
    bounded = True
    index = 0
    while True:
        low_digit = DIGITS.index(low[index]) if index < len(low) else 0
        high_digit = DIGITS.index(high[index]) if bounded else BASE
        if high_digit - low_digit > 1:
            return prefix + DIGITS[(low_digit + high_digit) // 2]
        prefix += DIGITS[low_digit]
        bounded = bounded and high_digit == low_digit
        index += 1


def _key_after(low: str) -> str:
    """Return a short key after another one.

    Args:
        low: The lower key, empty for an empty folder.

    Returns:
        The new key: it grows by one digit only every 60 additions at the end of a folder.
    """
    for index, digit in enumerate(low):
        if digit != DIGITS[-1]:
            return low[:index] + DIGITS[DIGITS.index(digit) + 1]
    return low + DIGITS[1]


def spread_keys(count: int) -> list[str]:
    """Return evenly spaced keys, in ascending order.

    Args:
        count: How many keys to create.

    Returns:
        The list of the keys, all with the same length before the removal of the trailing lowest digits.
    """
    width = 1
    while BASE**width <= count * 2:
        width += 1
    step = BASE**width // (count + 1)
    return [_encode(step * number, width) for number in range(1, count + 1)]


def _encode(value: int, width: int) -> str:
    """Write a number with the digits of the keys.

    Args:
        value: Positive number.
        width: Number of digits.

    Returns:
        The key, without trailing lowest digits.
    """
    text = ""
    for _ in range(width):
        value, digit = divmod(value, BASE)
        text = DIGITS[digit] + text
    return text.rstrip(DIGITS[0])
