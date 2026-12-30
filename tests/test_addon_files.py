"""Tests of the addon metadata, texts, settings and images."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from resources.lib.favmanager.kodi import icons, strings
from resources.lib.favmanager.kodi.addon import ADDON_ID
from resources.lib.favmanager.remote.remote_settings import RemoteKind

SOURCE_DIR = Path(__file__).resolve().parent.parent / "src"
LANGUAGE_DIR = SOURCE_DIR / "resources" / "language"
ENTRY = re.compile(r'msgctxt "#(\d+)"\nmsgid "(.*)"\nmsgstr "(.*)"\n')


def read_po(language: str) -> list[tuple[int, str, str]]:
    """Read the (id, msgid, msgstr) entries of a language file."""
    text = (LANGUAGE_DIR / f"resource.language.{language}" / "strings.po").read_text(encoding="utf-8")
    return [(int(number), source, translation) for number, source, translation in ENTRY.findall(text)]


def string_ids() -> set[int]:
    """Return the ids defined by the English language file."""
    return {number for number, _, _ in read_po("en_gb")}


def test_strings_have_the_same_ids_and_english_texts_in_every_language() -> None:
    """The two files describe the same strings and no id repeats."""
    english = read_po("en_gb")
    italian = read_po("it_it")

    assert english
    assert [entry[:2] for entry in english] == [entry[:2] for entry in italian]
    assert len({number for number, _, _ in english}) == len(english)


def test_strings_module_names_every_id_once() -> None:
    """Every id has exactly one name in strings.py."""
    values = [value for name, value in vars(strings).items() if name.isupper() and isinstance(value, int)]

    assert sorted(values) == sorted(string_ids())


def test_italian_texts_are_complete_and_keep_the_placeholders() -> None:
    """No Italian text is empty and the placeholders match the English ones."""
    for number, source, translation in read_po("it_it"):
        assert translation, number
        assert translation.count("{}") == source.count("{}"), number


def test_addon_xml_describes_the_addon() -> None:
    """Identity, dependencies and license of the addon."""
    addon = ET.parse(SOURCE_DIR / "addon.xml").getroot()

    assert addon.get("id") == "plugin.program.favourites.manager"
    assert addon.get("name") == "Favourites Manager"
    assert addon.get("provider-name") == "CrAcK75"
    imports = [(entry.get("addon"), entry.get("version")) for entry in addon.findall("requires/import")]
    assert imports == [("xbmc.python", "3.0.1")]
    assert addon.findtext("extension[@point='xbmc.addon.metadata']/license") == "GPL-3.0-or-later"


def test_addon_xml_is_ready_for_the_public() -> None:
    """The page of the addon in Kodi has texts in both languages, the contacts and the news of this version."""
    addon = ET.parse(SOURCE_DIR / "addon.xml").getroot()
    metadata = addon.find("extension[@point='xbmc.addon.metadata']")

    assert metadata is not None
    for name in ("summary", "description"):
        assert [entry.get("lang") for entry in metadata.findall(name) if entry.text] == ["en_GB", "it_IT"]
    assert metadata.findtext("forum") == "https://t.me/worldlivetv"
    assert metadata.findtext("website") == "https://worldlivetv.github.io/"
    assert (metadata.findtext("news") or "").split()[0] == f"v{addon.get('version')}"


def test_addon_xml_images_exist() -> None:
    """The images declared as assets are in the addon."""
    assets = list(ET.parse(SOURCE_DIR / "addon.xml").getroot().iterfind("extension/assets/*"))

    assert assets
    for asset in assets:
        assert (SOURCE_DIR / (asset.text or "")).is_file(), asset.text


def test_icons_module_names_only_files_of_the_addon() -> None:
    """Every icon is an image of the addon."""
    base = f"special://home/addons/{ADDON_ID}/"
    paths = [value for name, value in vars(icons).items() if name.isupper() and name[0] != "_" and value != ADDON_ID]

    assert paths
    for path in paths:
        assert path.startswith(base) and (SOURCE_DIR / path[len(base) :]).is_file(), path


def test_settings_labels_are_localized() -> None:
    """Every label and help of the settings is a string id."""
    root = ET.parse(SOURCE_DIR / "resources" / "settings.xml").getroot()
    values = [element.get(name) for element in root.iter() for name in ("label", "help") if element.get(name)]

    assert values
    ids = string_ids()
    for value in values:
        assert value is not None and value.isdigit() and int(value) in ids, value


def test_settings_need_a_destination_only_where_it_is_used() -> None:
    """The commands are off without a destination; a restore can use the safety copies of the device."""
    root = ET.parse(SOURCE_DIR / "resources" / "settings.xml").getroot()
    actions = {entry.get("id"): entry for entry in root.iter("setting") if entry.get("type") == "action"}

    needing = {key for key, entry in actions.items() if entry.find("dependencies/dependency[@type='enable']") is not None}
    assert needing == {"sync_now", "test_connection", "backup_now", "choose_server_folder"}
    assert set(actions) - needing == {"restore"}


def test_settings_have_an_option_for_every_kind_of_destination() -> None:
    """The values are those of ``RemoteKind``."""
    root = ET.parse(SOURCE_DIR / "resources" / "settings.xml").getroot()
    options = root.findall(".//setting[@id='remote_kind']/constraints/options/option")

    assert [int(option.text or "") for option in options] == [int(kind) for kind in RemoteKind]


def test_interface_is_the_first_setting_and_is_off() -> None:
    """The classic pages are what the user finds until the interface is turned on."""
    first = next(ET.parse(SOURCE_DIR / "resources" / "settings.xml").getroot().iter("setting"))

    assert (first.get("id"), first.findtext("default")) == ("window_enabled", "false")
