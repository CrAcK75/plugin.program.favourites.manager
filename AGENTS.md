# AGENTS.md - Favourites Manager (plugin.program.favourites.manager)

Rules for AI assistants that modify this Kodi addon (Python). Developer documentation (Italian): [README.md](README.md).

## What this project is

Kodi addon that keeps the favourites in folders and subfolders. One package for Kodi 21 (Omega) and 22 (Piers). The addon is in `src/`, the tests in `tests/`, the build tool in `tools/`. The checks to run by hand in Kodi are in [docs/PROVE-MANUALI.md](docs/PROVE-MANUALI.md). It is not a .NET project: of the global instructions only the rules that are not specific to .NET apply.

Layers of `src/resources/lib/favmanager/`, each one uses only those above it:

1. `core`: expected errors.
2. `model`: items, folders and their order. Pure.
3. `formats`: Kodi commands and the data of other programs. Pure.
4. `storage`: files of the library and of the images. Pure (standard library only).
5. `kodi`: the only layer, with `features` and the entry points, that imports `xbmc*` modules.
6. `features`: pages and commands of the addon.
7. `main.py`: table of the routes. `src/default.py` and `src/context.py` are the entry points of Kodi.

## Rules

1. The author, provider, company and copyright holder of this project is **CrAcK75**. This is the project exception to the default of the global instructions: never write another name in the files of the project.
2. The project is written from scratch. Never open, copy or translate code, texts, images or skin files of the old Super Favourites addon.
3. The name Favourites Manager is not translated.
4. Python 3.8 is the limit of syntax and library (Kodi 21 on Windows embeds it), and the code also runs on 3.14 and later: keep `from __future__ import annotations` (enforced by ruff); no `match`, `dataclass(slots=True)`, `StrEnum`, `removeprefix`, nor runtime-evaluated `X | Y`, `list[...]` or `collections.abc.Callable[...]`. In annotations, which the future import leaves unevaluated, write `X | None` and `list[...]` (ruff enforces it); outside annotations use `typing.Optional` and `typing.Callable`.
5. `model`, `formats`, `storage` and `core` never import `xbmc*` modules nor the `kodi` and `features` packages.
6. No dependencies on other addons: only `xbmc.python`.
7. An expected failure is an `AddonError` with an `ErrorCode`; `main.py` is the only place that shows it. Catch precise exception types only. Never use `eval`.
8. Log only with `addon.log("text %s", value)`, in English and never with f-strings. Never log credentials.
9. Every text shown to the user is a localized string: add the id to `kodi/strings.py` and the text to both `strings.po` files.
10. Use the Kodi dialogs only through `kodi/dialogs.py`; read the settings and the addon data folder only through `kodi/addon.py`.
11. Never keep `LibraryStore.edit()` open while a dialog waits for the user: ask first, then open the library, change it and close it.
12. The routes of `main.py` are written in the skins of the users as widgets: never rename `/`, `/folder/<item_id>` and `/open/<item_id>`.
13. The library file is written only by `LibraryStore`. A change of the format needs a new `SCHEMA_VERSION`; a file with a newer version is never overwritten.
14. Every change of an item goes through `Library`, which records when each field changed: the synchronization between devices needs it.
15. Never write `favourites.xml` of Kodi: Kodi keeps the favourites in memory and overwrites the file. Remove an entry only with `kodi/kodi_favourites.py`.
16. Do not set the video information tag on favourites listed in a widget: Kodi would treat them as videos.
17. Every module, class and function has an English docstring. Remove dead code instead of commenting it out. Add a test for every new behavior.
18. `src/resources/__init__.py` is the only `__init__.py`, on purpose: the folders below are found through it.
19. When a file is added to or removed from `src/`, update the `Compile` (`.py`) or `Content` (other files) items of `src/plugin.program.favourites.manager.pyproj` (`tests/test_pyproj.py` checks it).

## Commands

```
py -3.15 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
py -3.8 -m venv .venv\py38
.venv\py38\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m ruff check src tests tools
.venv\Scripts\python -m ruff format --check src tests tools
.venv\Scripts\python -m pyright
.venv\Scripts\python -m pytest -q
.venv\py38\Scripts\python -m pytest -q
.venv\Scripts\python tools\build.py --zip
```

`tools\build.py --deploy` overwrites the addon in the Kodi folder: run it only on explicit request. Never push.
