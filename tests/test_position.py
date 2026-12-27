"""Tests of the position keys."""

from __future__ import annotations

import random

import pytest

from resources.lib.favmanager.model.position import key_between, spread_keys


def test_key_between_random_insertions_keep_the_order():
    generator = random.Random(1)
    keys: list[str] = []
    for _ in range(3000):
        index = generator.randint(0, len(keys))
        low = keys[index - 1] if index else ""
        high = keys[index] if index < len(keys) else ""

        key = key_between(low, high)

        assert low < key
        assert not high or key < high
        assert not key.endswith("0")
        keys.insert(index, key)


def test_key_between_at_the_end_grows_slowly():
    key = ""
    for _ in range(2000):
        following = key_between(key, "")
        assert key < following
        key = following

    assert len(key) < 40


def test_key_between_at_the_start_always_finds_a_key():
    key = key_between("", "")
    for _ in range(500):
        previous = key_between("", key)
        assert "" < previous < key
        key = previous


@pytest.mark.parametrize(("low", "high"), [("V", "V"), ("W", "V")])
def test_key_between_without_room_raises(low: str, high: str):
    with pytest.raises(ValueError, match="No position"):
        key_between(low, high)


@pytest.mark.parametrize("count", [0, 1, 30, 31, 61, 62, 500, 5000])
def test_spread_keys_are_ordered_and_leave_room(count: int):
    keys = spread_keys(count)

    assert len(keys) == count
    assert keys == sorted(set(keys))
    assert all(low < key_between(low, high) < high for low, high in zip(keys, keys[1:]))
