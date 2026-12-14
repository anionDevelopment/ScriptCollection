import os
import tempfile
import unittest
from ..ScriptCollection.AndroidStringResources import AndroidStringResources
from ..ScriptCollection.AndroidTranslationsOrganizer import AndroidTranslationsOrganizer
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.XliffHelper import XliffHelper
from ..ScriptCollection.XliffPlaceholders import XliffPlaceholders


class AndroidTranslationsOrganizerTests(unittest.TestCase):

    default_strings = """    <string name="greeting">Hello</string>
    <string name="copied">Copied %1$s</string>
    <string name="app_name" translatable="false">App</string>
    <string-array name="options">
        <item>One</item>
        <item>Two</item>
    </string-array>
    <plurals name="files">
        <item quantity="one">%d file</item>
        <item quantity="other">%d files</item>
    </plurals>"""

    @staticmethod
    def __write_resources(res_folder: str, folder_name: str, content: str, filename: str = "strings.xml") -> None:
        folder = os.path.join(res_folder, folder_name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, filename), "w", encoding="utf-8", newline="\n") as file:
            file.write(f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n{content}\n</resources>\n')

    @staticmethod
    def __organize(folder: str, cultures: list[str]) -> None:
        AndroidTranslationsOrganizer().organize_translations(ScriptCollectionCore(), os.path.join(folder, "res"), os.path.join(folder, "xlf"), cultures)

    @staticmethod
    def __set_target(folder: str, culture: str, unit_id: str, target: str) -> None:
        file = os.path.join(folder, "xlf", f"messages.{culture}.xlf")
        units = XliffHelper.read_units(file)
        unit = next(unit for unit in units if unit.get("id") == unit_id)
        source_element = unit.find(XliffHelper.qualified_name("segment")).find(XliffHelper.qualified_name("source"))
        source = XliffPlaceholders.get_text(source_element, source_element)
        units[units.index(unit)] = XliffHelper.build_unit(unit_id, source, target)
        XliffHelper.write_xliff2_file(file, "en", culture, "android", "src/main/res/values", units)

    @staticmethod
    def __read(folder: str, folder_name: str) -> dict:
        resources = AndroidStringResources.read_folder(os.path.join(folder, "res", folder_name))
        return {resource.name: {key: text.value for key, text in resource.texts.items()} for resources_of_file in resources.values() for resource in resources_of_file}

    def test_decode_applies_the_rules_of_android_resources(self) -> None:
        assert AndroidStringResources.decode("Don\\'t   stop\\n  now ") == "Don't stop\n now"
        assert AndroidStringResources.decode('"Diff:   "') == "Diff:   "

    def test_encode_and_decode_are_inverse(self) -> None:
        for text in ["It's a \"test\"", "@home", "?", " leading and  double ", "a\\b\nc\td"]:
            with self.subTest(text=text):
                assert AndroidStringResources.decode(AndroidStringResources.encode(text)) == text

    def test_existing_translations_are_taken_over_and_orphaned_ones_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            res_folder = os.path.join(folder, "res")
            self.__write_resources(res_folder, "values", self.default_strings)
            self.__write_resources(res_folder, "values-de", '<string name="greeting">Hallo</string>\n<string name="orphan">Alt</string>')

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            assert self.__read(folder, "values-de") == {"greeting": {None: "Hallo"}}
            assert len(XliffHelper.read_units(os.path.join(folder, "xlf", "messages.de.xlf"))) == len(XliffHelper.read_units(os.path.join(folder, "xlf", "messages.xlf")))

    def test_the_resources_are_generated_out_of_the_xlf_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            res_folder = os.path.join(folder, "res")
            self.__write_resources(res_folder, "values", self.default_strings)
            self.__write_resources(res_folder, "values-night", "<color name=\"background\">#000000</color>", "colors.xml")
            self.__organize(folder, ["en", "de"])
            self.__set_target(folder, "de", "string.greeting", " Hallo's ")
            self.__write_resources(res_folder, "values-de", '<string name="copied">Manual change</string>')

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            assert self.__read(folder, "values-de") == {"greeting": {None: "Hallo's"}}
            assert os.path.isfile(os.path.join(res_folder, "values-night", "colors.xml"))

    def test_incomplete_arrays_of_a_desired_culture_are_filled_by_the_language(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_resources(os.path.join(folder, "res"), "values", self.default_strings)
            self.__organize(folder, ["en", "de", "de-AT"])
            self.__set_target(folder, "de", "string-array.options.0", "Eins")
            self.__set_target(folder, "de-AT", "string-array.options.1", "Zwoa")

            # act
            self.__organize(folder, ["en", "de", "de-AT"])

            # assert
            assert self.__read(folder, "values-de-rAT") == {"options": {0: "Eins", 1: "Zwoa"}}
            assert self.__read(folder, "values-de") == {"options": {0: "Eins", 1: "Two"}}

    def test_translation_with_additional_format_argument_is_rejected(self) -> None:
        for translation in ["%1$s und %2$s", "% s kopiert"]:
            with self.subTest(translation=translation), tempfile.TemporaryDirectory() as folder:
                # arrange
                self.__write_resources(os.path.join(folder, "res"), "values", self.default_strings)
                self.__organize(folder, ["en", "de"])
                self.__set_target(folder, "de", "string.copied", translation)

                # act and assert
                with self.assertRaises(Exception):
                    self.__organize(folder, ["en", "de"])

    def test_placeholders_are_ph_elements_in_the_xlf_files_and_format_specifiers_in_the_resources(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_resources(os.path.join(folder, "res"), "values", self.default_strings)
            self.__organize(folder, ["en", "de"])
            self.__set_target(folder, "de", "string.copied", "%1$s kopiert")

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            unit = next(unit for unit in XliffHelper.read_units(os.path.join(folder, "xlf", "messages.de.xlf")) if unit.get("id") == "string.copied")
            segment = unit.find(XliffHelper.qualified_name("segment"))
            for element_name in ["source", "target"]:
                placeholders = segment.find(XliffHelper.qualified_name(element_name)).findall(XliffHelper.qualified_name("ph"))
                assert [(placeholder.get("id"), placeholder.get("equiv")) for placeholder in placeholders] == [("0", "%1$s")]
            assert segment.get("state") == "translated"
            assert self.__read(folder, "values-de")["copied"] == {None: "%1$s kopiert"}

    def test_tags_of_a_text_with_markup_are_ph_elements_in_the_xlf_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_resources(os.path.join(folder, "res"), "values", '<string name="hint">Tap <b>here</b></string>')

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            unit = XliffHelper.read_units(os.path.join(folder, "xlf", "messages.xlf"))[0]
            source = unit.find(XliffHelper.qualified_name("segment")).find(XliffHelper.qualified_name("source"))
            assert [placeholder.get("equiv") for placeholder in source.findall(XliffHelper.qualified_name("ph"))] == ["<b>", "</b>"]
            assert XliffPlaceholders.get_text(source, source) == "Tap <b>here</b>"

    def test_a_translated_xlf_file_with_placeholders_as_text_keeps_its_translations(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            # A file of an older version of ScriptCollection contains the placeholders as text.
            self.__write_resources(os.path.join(folder, "res"), "values", '<string name="copied">Copied %1$s</string>')
            os.makedirs(os.path.join(folder, "xlf"))
            XliffHelper.write_xliff2_file(os.path.join(folder, "xlf", "messages.de.xlf"), "en", "de", "android", "src/main/res/values", [XliffHelper.build_unit("string.copied", "Copied %1$s", "%1$s kopiert")])

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            segment = XliffHelper.read_units(os.path.join(folder, "xlf", "messages.de.xlf"))[0].find(XliffHelper.qualified_name("segment"))
            assert segment.get("state") == "translated"
            assert len(segment.find(XliffHelper.qualified_name("target")).findall(XliffHelper.qualified_name("ph"))) == 1
            assert self.__read(folder, "values-de") == {"copied": {None: "%1$s kopiert"}}

    def test_culture_without_its_language_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.__write_resources(os.path.join(folder, "res"), "values", self.default_strings)

            with self.assertRaises(Exception):
                self.__organize(folder, ["en", "de-AT"])

    def test_translations_of_an_unlisted_culture_are_not_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            res_folder = os.path.join(folder, "res")
            self.__write_resources(res_folder, "values", self.default_strings)
            self.__write_resources(res_folder, "values-fr", '<string name="greeting">Salut</string>')

            # act and assert
            with self.assertRaises(Exception):
                self.__organize(folder, ["en", "de"])
            assert self.__read(folder, "values-fr") == {"greeting": {None: "Salut"}}

    def test_all_written_files_have_lf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            res_folder = os.path.join(folder, "res")
            self.__write_resources(res_folder, "values", self.default_strings)
            self.__write_resources(res_folder, "values-de", '<string name="greeting">Hallo</string>')
            self.__write_resources(res_folder, "values-de", '<color name="background">#000000</color>\n<string name="orphan">Alt</string>', "other.xml")
            for name, content in self.__read_all_files(folder).items():
                with open(name, "wb") as file:
                    file.write(content.replace(b"\n", b"\r\n"))

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            default_file = os.path.join(res_folder, "values", "strings.xml")
            for name, content in self.__read_all_files(folder).items():
                if name != default_file:# the default-resources are not written by the organizer
                    assert b"\r" not in content, name

    def test_a_second_run_does_not_change_anything(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_resources(os.path.join(folder, "res"), "values", self.default_strings)
            self.__write_resources(os.path.join(folder, "res"), "values-de", '<string name="greeting">"Hallo  Welt "</string>')
            self.__organize(folder, ["en", "de"])
            before = self.__read_all_files(folder)

            # act
            self.__organize(folder, ["en", "de"])

            # assert
            assert self.__read_all_files(folder) == before

    @staticmethod
    def __read_all_files(folder: str) -> dict[str, bytes]:
        result: dict[str, bytes] = {}
        for directory, _, files in os.walk(folder):
            for name in files:
                with open(os.path.join(directory, name), "rb") as file:
                    result[os.path.join(directory, name)] = file.read()
        return result
