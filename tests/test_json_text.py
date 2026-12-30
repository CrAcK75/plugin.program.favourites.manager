"""Tests of the reading of JSON texts, also in the sub-interpreters where Kodi runs the scripts."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from resources.lib.favmanager.core.json_text import parse_json
from resources.lib.favmanager.model.item import ROOT_ID
from resources.lib.favmanager.storage.library_store import LIBRARY_FILE, LibraryStore

SOURCE_DIR = Path(__file__).resolve().parent.parent / "src"
RUNS = 4
# A separate process, because the C code of json remembers the class of the error for the whole process.
RUNNER = """
import sys
import _xxsubinterpreters as interpreters

for _ in range(int(sys.argv[1])):
    interpreter = interpreters.create()
    interpreters.run_string(interpreter, sys.argv[2])
    interpreters.destroy(interpreter)
"""
READ_INVALID_TEXT = """
from resources.lib.favmanager.core.json_text import parse_json

try:
    parse_json("{broken")
except ValueError:
    print("ValueError")
"""
READ_LIBRARY = """
from pathlib import Path
from resources.lib.favmanager.storage.library_store import LibraryStore

store = LibraryStore(Path(FOLDER), lambda text: None)
print([item.name for item in store.load().children("root")], store.is_intact())
"""


def run_in_sub_interpreters(script: str) -> list[str]:
    """Run a script in some sub-interpreters, one after the other as Kodi does, and return the printed lines."""
    pytest.importorskip("_xxsubinterpreters", reason="this Python has another module for the sub-interpreters")
    script = f"import sys\nsys.path.insert(0, {str(SOURCE_DIR)!r})\n{script}"
    result = subprocess.run([sys.executable, "-c", RUNNER, str(RUNS), script], capture_output=True, text=True, check=False, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_valid_text_is_decoded() -> None:
    """The values are those of the standard library."""
    assert parse_json('{"a": [1, true, null, "\u00e8"]}') == {"a": [1, True, None, "\u00e8"]}


@pytest.mark.parametrize("text", ["", "{broken", "[1,]", '"\n"', pytest.param("[" * 200_000, id="deep")])
def test_invalid_text_raises_value_error(text: str) -> None:
    """Also with too many levels."""
    with pytest.raises(ValueError):
        parse_json(text)


def test_name_error_of_python_38_becomes_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """The error of a closed interpreter, on every version of Python."""

    def fail(_text: str) -> object:
        raise NameError("name 'ValueError' is not defined")

    monkeypatch.setattr(json, "loads", fail)

    with pytest.raises(ValueError):
        parse_json("{broken")


def test_invalid_text_raises_value_error_in_every_sub_interpreter() -> None:
    """The first interpreter is already closed when the others read."""
    assert run_in_sub_interpreters(READ_INVALID_TEXT) == ["ValueError"] * RUNS


def test_damaged_library_falls_back_to_its_copy_in_every_sub_interpreter(tmp_path: Path) -> None:
    """Every script started by Kodi shows the favourites of the copy."""
    store = LibraryStore(tmp_path, lambda _text: None)
    for name in ("one", "two"):
        with store.edit() as library:
            library.add_folder(ROOT_ID, name)
    (tmp_path / LIBRARY_FILE).write_bytes(b"{broken")

    lines = run_in_sub_interpreters(READ_LIBRARY.replace("FOLDER", repr(str(tmp_path))))

    assert lines == ["['one'] False"] * RUNS
