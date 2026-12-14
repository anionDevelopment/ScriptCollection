import re
import unittest
import xml.etree.ElementTree as ET
from ..ScriptCollection.XliffHelper import XliffHelper
from ..ScriptCollection.XliffPlaceholders import XliffPlaceholders


class XliffPlaceholdersTests(unittest.TestCase):

    format_specifier_pattern = re.compile(r"%(?:[0-9]+\$)?[a-zA-Z]")
    named_argument_pattern = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")

    @staticmethod
    def __get_segment(unit: ET.Element) -> ET.Element:
        return unit.find(XliffHelper.qualified_name("segment"))

    @staticmethod
    def __get_source(unit: ET.Element) -> ET.Element:
        return XliffPlaceholdersTests.__get_segment(unit).find(XliffHelper.qualified_name("source"))

    @staticmethod
    def __get_target(unit: ET.Element) -> ET.Element:
        return XliffPlaceholdersTests.__get_segment(unit).find(XliffHelper.qualified_name("target"))

    @staticmethod
    def __get_placeholders(element: ET.Element) -> list[tuple[str, str]]:
        return [(placeholder.get("id"), placeholder.get("equiv")) for placeholder in element.findall(XliffHelper.qualified_name("ph"))]

    def test_convert_placeholders_of_unit_replaces_the_placeholders_of_the_source_by_ph_elements(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "%1$s on %2$s", None)

        # act
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.format_specifier_pattern)

        # assert
        source = self.__get_source(unit)
        assert self.__get_placeholders(source) == [("0", "%1$s"), ("1", "%2$s")]
        assert source.findall(XliffHelper.qualified_name("ph"))[0].get("disp") == "%1$s"
        assert source.text is None
        assert source.findall(XliffHelper.qualified_name("ph"))[0].tail == " on "

    def test_convert_placeholders_of_unit_gives_a_placeholder_of_the_target_the_id_of_the_same_placeholder_of_the_source(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "%1$s on %2$s", "%2$s の %1$s")

        # act
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.format_specifier_pattern)

        # assert
        assert self.__get_placeholders(self.__get_target(unit)) == [("1", "%2$s"), ("0", "%1$s")]

    def test_convert_placeholders_of_unit_keeps_a_placeholder_of_the_target_which_the_source_does_not_have_as_text(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "Hello {name}", "Hallo {name} und {other}")

        # act
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)

        # assert
        target = self.__get_target(unit)
        assert self.__get_placeholders(target) == [("0", "{name}")]
        assert target.findall(XliffHelper.qualified_name("ph"))[0].tail == " und {other}"

    def test_convert_placeholders_of_unit_is_idempotent(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "Hello {name}", "Hallo {name}")
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)
        expected = ET.tostring(unit, encoding="unicode")

        # act
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)

        # assert
        assert ET.tostring(unit, encoding="unicode") == expected

    def test_get_text_returns_the_text_in_the_syntax_of_the_tool(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "%1$s on %2$s", "%2$s の %1$s")
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.format_specifier_pattern)
        source = self.__get_source(unit)

        # act and assert
        assert XliffPlaceholders.get_text(source, source) == "%1$s on %2$s"
        assert XliffPlaceholders.get_text(self.__get_target(unit), source) == "%2$s の %1$s"

    def test_get_text_uses_the_placeholder_of_the_source(self) -> None:
        # arrange
        # A translation-tool must not be able to change a placeholder, so only its id is relevant.
        unit = XliffHelper.build_unit("u", "Hello {name}", "Hallo {name}")
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)
        self.__get_target(unit).find(XliffHelper.qualified_name("ph")).set("equiv", "{changed}")

        # act and assert
        assert XliffPlaceholders.get_text(self.__get_target(unit), self.__get_source(unit)) == "Hallo {name}"

    def test_get_text_rejects_a_placeholder_which_the_source_does_not_have(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "Hello {name}", "Hallo {name}")
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)
        self.__get_target(unit).find(XliffHelper.qualified_name("ph")).set("id", "5")

        # act and assert
        with self.assertRaises(Exception):
            XliffPlaceholders.get_text(self.__get_target(unit), self.__get_source(unit))

    def test_get_text_with_tokens_and_set_text_from_tokens_restore_the_inline_elements(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "Create {type} in {parent}", None)
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)
        source = self.__get_source(unit)
        target = ET.SubElement(self.__get_segment(unit), XliffHelper.qualified_name("target"))

        # act
        text_with_tokens = XliffPlaceholders.get_text_with_tokens(source)
        XliffPlaceholders.set_text_from_tokens(target, "{ph1} enthält jetzt {ph0}", source)

        # assert
        assert text_with_tokens == "Create {ph0} in {ph1}"
        assert self.__get_placeholders(target) == [("1", "{parent}"), ("0", "{type}")]
        assert XliffPlaceholders.get_text(target, source) == "{parent} enthält jetzt {type}"

    def test_set_text_from_tokens_rejects_a_translation_without_every_token(self) -> None:
        # arrange
        unit = XliffHelper.build_unit("u", "Hello {name}", None)
        XliffPlaceholders.convert_placeholders_of_unit(unit, self.named_argument_pattern)
        target = ET.SubElement(self.__get_segment(unit), XliffHelper.qualified_name("target"))

        # act and assert
        with self.assertRaises(Exception):
            XliffPlaceholders.set_text_from_tokens(target, "Hallo", self.__get_source(unit))

    def test_has_text_besides_inline_elements(self) -> None:
        # arrange
        only_placeholder = XliffHelper.build_unit("u", " {name} ", None)
        with_text = XliffHelper.build_unit("v", "Hello {name}", None)
        XliffPlaceholders.convert_placeholders_of_unit(only_placeholder, self.named_argument_pattern)
        XliffPlaceholders.convert_placeholders_of_unit(with_text, self.named_argument_pattern)

        # act and assert
        assert not XliffPlaceholders.has_text_besides_inline_elements(self.__get_source(only_placeholder))
        assert XliffPlaceholders.has_text_besides_inline_elements(self.__get_source(with_text))
