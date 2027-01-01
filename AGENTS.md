# AGENTS.md - Favourites Manager (plugin.program.favourites.manager)

Rules for AI assistants that modify this Kodi addon (Python). Developer documentation (Italian): [README.md](README.md).

## What this project is

Kodi addon that keeps the favourites in folders and subfolders. One package for Kodi 21 (Omega) and 22 (Piers). The addon is in `src/`, the tests in `tests/`, the tools that build and publish it in `tools/`, the publish Action in `.github/workflows/publish.yml`. The checks to run by hand in Kodi are in [docs/PROVE-MANUALI.md](docs/PROVE-MANUALI.md). It is not a .NET project: of the global instructions only the rules that are not specific to .NET apply.

Layers of `src/resources/lib/favmanager/`, each one uses only those above it:

1. `core`: expected errors and reading of the JSON texts.
2. `model`: items, folders, their order and the merge of two libraries. Pure.
3. `formats`: Kodi commands. Pure.
4. `storage`: files of the library, of the images and of the synchronization. Pure (standard library only).
5. `remote`: folders outside the addon (common interface, FTP and FTPS) and synchronization. Pure.
6. `kodi`: the only layer, with `features`, `window` and the entry points, that imports `xbmc*` modules.
7. `features`: pages and commands of the addon.
8. `window`: the full screen interface. `window/shelf.py` is pure.
9. `main.py`: table of the routes. `src/default.py`, `src/context.py` and `src/service.py` are the entry points of Kodi.

## Rules

1. The author, provider, company and copyright holder of this project is **CrAcK75**. This is the project exception to the default of the global instructions: never write another name in the files of the project.
2. The project is written from scratch. Never open, copy or translate code, texts, images or skin files of the old Super Favourites addon.
3. The name Favourites Manager is not translated.
4. Python 3.8 is the limit of syntax and library (Kodi 21 on Windows embeds it), and the code also runs on 3.14 and later: keep `from __future__ import annotations` (enforced by ruff); no `match`, `dataclass(slots=True)`, `StrEnum`, `removeprefix`, nor runtime-evaluated `X | Y`, `list[...]` or `collections.abc.Callable[...]`. In annotations, which the future import leaves unevaluated, write `X | None` and `list[...]` (ruff enforces it); outside annotations use `typing.Optional` and `typing.Callable`.
5. `model`, `formats`, `storage`, `remote` and `core` never import `xbmc*` modules nor the `kodi`, `features` and `window` packages; neither does `window/shelf.py`.
6. No dependencies on other addons: only `xbmc.python`. The only optional one, granted by the user, is `vfs.sftp` for the SFTP destinations: never add it to `<requires>`, and name it only in `kodi/sftp_folder.py`.
7. An expected failure is an `AddonError` with an `ErrorCode`; `main.py` is the only place that shows it, except the result of the connection test, which `features/connection_test.py` tells in a window, good or bad; a destination not chosen yet and the missing `vfs.sftp` are not errors for the user, who is asked to add what is missing. Catch precise exception types only. Never use `eval`.
8. Log only with `addon.log("text %s", value)`, in English and never with f-strings. Never log credentials. The path of a Kodi folder can contain credentials: never log it nor put it in an error.
9. Every text shown to the user is a localized string: add the id to `kodi/strings.py` and the text to both `strings.po` files.
10. Use the Kodi dialogs only through `kodi/dialogs.py`; read the settings and the addon data folder only through `kodi/addon.py`.
11. Never keep `LibraryStore.edit()` open while a dialog waits for the user: ask first, then open the library, change it and close it.
12. The routes `/`, `/folder/<item_id>`, `/open/<item_id>`, `/addon/<addon_id>` and `/image-folder` are a public API: the users keep them in the widgets of the skins and other addons open them. Never rename them.
13. The library file is written only by `LibraryStore`. A change of the format needs a new `SCHEMA_VERSION`; a file with a newer version is never overwritten. Every version keeps reading the older schemas.
14. Every change of an item goes through `Library`, which records when each field changed: the synchronization between devices needs it. Only `Library.adopt` keeps the stamps that it receives, for the result of a merge.
15. Never write `favourites.xml` of Kodi: Kodi keeps the favourites in memory and overwrites the file. Remove an entry only with `kodi/kodi_favourites.py`.
16. Do not set the video information tag on favourites listed in a widget: Kodi would treat them as videos. Reading the tag is safe only on the item of the context menu, which is a copy (`kodi/video_info.py`).
17. Every module, class and function has an English docstring. Remove dead code instead of commenting it out. Add a test for every new behavior.
18. `src/resources/__init__.py` is the only `__init__.py`, on purpose: the folders below are found through it.
19. When a file is added to or removed from `src/`, update the `Compile` (`.py`) or `Content` (other files) items of `src/plugin.program.favourites.manager.pyproj` (`tests/test_pyproj.py` checks it).
20. Reach a remote folder only through `RemoteFolder`, opened by `kodi/remote_access.py`. A folder that cannot be reached is an error, never an empty folder.
21. Write a remote file only with `write_safely`. With SFTP never call `xbmcvfs.mkdirs`, which writes the password to the Kodi log, and never list a folder with the same path used for its files (`_LISTING_SUFFIX` of `kodi/sftp_folder.py`): Kodi would then not find them.
22. A backup and the shared document never contain settings or credentials, and a device deletes only its own backups.
23. A restore checks the whole zip before the library is changed. A restore, and a synchronization that takes away many items, save a safety copy first.
24. An item is deleted only by `Library.delete`, which moves it to the trash; only `Library.purge` removes it for good. A page lists `Library.shown_children`, never the hidden items.
25. The id of the section of an addon comes from `model/section.py` and is the same on every device: never change its namespace nor use a random id, and find a section by its id, never by its name.
26. Never name an addon in the code to give it a special treatment: the origin of a favourite is the id in its `plugin://` URL. Never write here a folder or a category of an addon: only the addon proposes them (rule 35).
27. Take the icons of the addon only from `kodi/icons.py`; an image chosen by the user always wins.
28. Publication: the Action publishes when a `v*` tag is pushed, so never create nor push tags. Run `tools/build.py publish` on the real clone of the site only when the user asks for it, otherwise use a temporary copy; the tool never commits nor pushes the site, only the Action does. In the Action keep the checkout of World Live TV 2 next to that of this addon, and take the keys only from the secrets `PAGES_DEPLOY_KEY` and `WLTV_DEPLOY_KEY`. A beta goes to `repo_dev/`, a stable version to `repo/` and `repo_dev/`: Kodi looks for a dependency only in the channel of the addon that requires it.
29. The tools use only the standard library. Import the publishing tools of World Live TV 2 (`../plugin.video.wltv/tools`) only in `tools/wltv_tools.py`, never copy them, and never change that repository from here. The addon in `src/` never depends on it.
30. The rules of the merge are only in `model/merge.py`: field by field against the last common version, a change wins over a deletion, and without a common version nothing is removed. Never decide by the clock what the base can tell.
31. `remote/synchronizer.py` writes in this order: images, shared document, library, base. Keep it: an interruption at any point must lose nothing (`tests/test_synchronizer.py`). Read the shared document again just before and just after writing it, and never treat a failed reading as a missing document.
32. A change of the shared document needs a new `FORMAT` in `storage/shared_document.py`; a newer one is never overwritten. Never change the names of the files in `remote/shared_folder.py`: every device must find them.
33. Commands and image paths can contain credentials: the synchronization never writes their values to the log.
34. In `settings.xml` a command that needs the destination is disabled until it is complete, and the restore never is: it can use the safety copies. A button that runs a command keeps `<close>true</close>`, which saves the typed values first. In Python change a setting only through a variable that keeps the `Addon` object: Kodi loses the values written by `Addon(...).getSettings().setString(...)`, without an error. The synchronization is off until the user turns it on. `AutomaticSync` never opens a dialog, tells nothing during the playback and tells a failure only once.
35. The property `favourites.folders` of a list item is a public API: a JSON list of `{"id": ..., "name": ...}`, the recommended folder first. Never change its name, its format nor the id of the folder, `proposed_folder_id` of `model/section.py`. The value comes from other addons: read it only with `formats/proposed_folders.py`, which ignores what is not valid, and never log it. The property `favourites.image` is also a public API: the image of the favourite, which wins over the images of the item (`features/add_item.py`).
36. An addition from an addon always asks for the folder, with `choose_in_section`, which only reads the library. The section and the chosen folder are created in the same `LibraryStore.edit()` that saves the favourite: a cancelled addition leaves nothing.
37. The kind, the year and the plot of a favourite come only from the video tag of its item, read by `kodi/video_info.py`; a season and an episode count as a series. Adding again a favourite fills only its empty fields.
38. The content of a page is decided only by `model/page_content.py`: the choice of the user wins, and a subfolder counts as something else. Give an image to Kodi as `poster` only when `is_poster` of `kodi/images.py` accepts it: the skins write the name of a title only when it has no poster, so an icon must never be one. Keep the property `WatchedEpisodes` of the series: without it Estuary marks them all as watched.
39. When a new `FORMAT` or `SCHEMA_VERSION` stops the devices that are not updated yet, tell it in the README and in the news of the version.
40. Full screen interface (`window/`, setting `window_enabled`, route `/window`): `/` always answers with its entries, and the window opens after them only when `windows.wait_until_shown()` says that the user opened the page. The other public routes never open it. Open it only through `open_window()` of `window/launcher.py`, which activates the home of Kodi first and brings back the one already open.
41. The menus of the pages (`ListEntry.menu`, `item_menu()`) hold URLs, not Kodi commands: the interface runs them in its own script with `run_url()` of `main.py`, passed as `Commands`, and then reads the library again. Never write a second implementation of a command for the interface, and refresh a page only with `manage.refresh()`, which does nothing over the interface. Every command that a page has below its entries must have a place in the interface too.
42. Loading the skin again destroys the controls of an open window: never keep a control nor call `getSelectedPosition()`, because Kodi crashes. Read the selected row with `_selected_position()` of `LibraryWindow`, which knows the rows by the number of their filling. Kodi calls `onInit` again after the reload and at every return: everything shown is written there. The mouse selects the rows that it goes over: only a click or a key shows them. Never open two things together: `Opener` and `LATE_CLICK_SECONDS` ignore the second quick click.
43. Keep a single resolution folder in `resources/skins/Window` (`1080i`): with two Kodi only looks in the one closest to the screen. The control ids of the XML are the constants of `window/library_window.py`. Keep `<defaultcontrol>`: after a click on an empty place the keys would do nothing. The texts use `font13` when a font of Estuary is missing: try every change also with another skin. Slate and the gold of the icon are the colours of this addon; the look must not resemble the one of the YouTube addon.
44. Decode JSON only with `parse_json()` of `core/json_text.py`, never with `json.loads`: in Kodi 21 an invalid text can raise a `NameError` there, which would escape `except ValueError`.
45. `/image-folder` (`features/image_folder.py`) is how an addon tells where the images of its favourites are now: never change its parameters `targets` and `folder`, read them only with `formats/image_folder.py` and never log their values. Never find out here that an address changed, nor why: only the addon knows it (rule 26). Keep `sync.bring_up_to_date()` before the change, because a change wins over a deletion, and write nothing when it fails or when no address changes.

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

`tools\build.py --deploy` overwrites the addon in the Kodi folder: run it only on explicit request. `tools\build.py publish --pages-dir <folder> [--dry-run]` follows rule 28. Never push.
