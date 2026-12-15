import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from ..ScriptCollection.ArbTranslationsOrganizer import ArbTranslationsOrganizer
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.XliffHelper import XliffHelper


class ArbTranslationsOrganizerTests(unittest.TestCase):

    @staticmethod
    def __write_arb(folder: str, language: str, content: dict) -> None:
        os.makedirs(os.path.join(folder, "arb"), exist_ok=True)
        with open(os.path.join(folder, "arb", f"app_{language}.arb"), "w", encoding="utf-8", newline="\n") as file:
            json.dump(content, file)

    @staticmethod
    def __read_arb(folder: str, language: str) -> dict:
        with open(os.path.join(folder, "arb", f"app_{language}.arb"), "r", encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def __organize(folder: str) -> None:
        ArbTranslationsOrganizer().organize_translations(ScriptCollectionCore(), os.path.join(folder, "arb"), os.path.join(folder, "xlf"), ["de"])

    @staticmethod
    def __read_segment(folder: str, filename: str) -> ET.Element:
        return XliffHelper.read_units(os.path.join(folder, "xlf", filename))[0].find(XliffHelper.qualified_name("segment"))

    @staticmethod
    def __get_placeholders(element: ET.Element) -> list[tuple[str, str]]:
        return [(placeholder.get("id"), placeholder.get("equiv")) for placeholder in element.findall(XliffHelper.qualified_name("ph"))]

    def test_placeholders_are_ph_elements_in_the_xlf_files_and_named_arguments_in_the_arb_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_arb(folder, "en", {"@@locale": "en", "greeting": "Hello {name}", "@greeting": {"placeholders": {"name": {"type": "String"}}}})
            self.__write_arb(folder, "de", {"@@locale": "de", "greeting": "Hallo {name}"})

            # act
            self.__organize(folder)

            # assert
            base_segment = self.__read_segment(folder, "messages.xlf")
            assert self.__get_placeholders(base_segment.find(XliffHelper.qualified_name("source"))) == [("0", "{name}")]
            segment = self.__read_segment(folder, "messages.de.xlf")
            assert segment.get("state") == "translated"
            assert self.__get_placeholders(segment.find(XliffHelper.qualified_name("target"))) == [("0", "{name}")]
            assert self.__read_arb(folder, "de")["greeting"] == "Hallo {name}"

    def test_a_translated_xlf_file_with_placeholders_as_text_keeps_its_translations(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            # A file of an older version of ScriptCollection contains the placeholders as text.
            self.__write_arb(folder, "en", {"@@locale": "en", "greeting": "Hello {name}"})
            os.makedirs(os.path.join(folder, "xlf"))
            XliffHelper.write_xliff2_file(os.path.join(folder, "xlf", "messages.de.xlf"), "en", "de", "flutterl10n", "app_en.arb", [XliffHelper.build_unit("greeting", "Hello {name}", "Servus {name}")])

            # act
            self.__organize(folder)

            # assert
            segment = self.__read_segment(folder, "messages.de.xlf")
            assert segment.get("state") == "translated"
            assert self.__get_placeholders(segment.find(XliffHelper.qualified_name("target"))) == [("0", "{name}")]
            assert self.__read_arb(folder, "de")["greeting"] == "Servus {name}"

    def test_the_files_of_languages_which_are_not_contained_anymore_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_arb(folder, "en", {"@@locale": "en", "greeting": "Hello"})
            self.__write_arb(folder, "de", {"@@locale": "de", "greeting": "Hallo"})
            self.__write_arb(folder, "ru", {"@@locale": "ru", "greeting": "Privet"})
            self.__write_arb(folder, "zh_CN", {"@@locale": "zh_CN", "greeting": "Ni hao"})
            os.makedirs(os.path.join(folder, "xlf"))
            XliffHelper.write_xliff2_file(os.path.join(folder, "xlf", "messages.ru.xlf"), "en", "ru", "flutterl10n", "app_en.arb", [XliffHelper.build_unit("greeting", "Hello", "Privet")])

            # act
            self.__organize(folder)

            # assert
            assert sorted(os.listdir(os.path.join(folder, "arb"))) == ["app_de.arb", "app_en.arb"]
            assert sorted(os.listdir(os.path.join(folder, "xlf"))) == ["messages.de.xlf", "messages.xlf"]
