import copy
import re
import xml.etree.ElementTree as ET
from .GeneralUtilities import GeneralUtilities
from .XliffHelper import XliffHelper


class XliffPlaceholders:
    """Converts the placeholders of a text between the syntax of a tool and the XLIFF 2.0 placeholder-element <ph>.

    Every tool has its own syntax for placeholders (for example "%1$s" in the resources of android or "{name}" in an
    arb-file of flutter). In the XLIFF-files every placeholder is a <ph>-element, independent of the tool, so that a
    translation-tool (for example a CAT-tool or the translation-step of ScriptCollection) recognizes it as placeholder
    and does not translate or damage it. The attributes "equiv" and "disp" of a <ph> contain the placeholder in the
    syntax of the tool, so the conversion back into the syntax of the tool is lossless.

    The "id" of a <ph> in a target is the one of the <ph> with the same placeholder in the source of its segment, as
    XLIFF 2.0 requires. The conversion back into the syntax of the tool uses the placeholder of the source, so a
    translation can not change a placeholder."""

    @staticmethod
    @GeneralUtilities.check_arguments
    def convert_placeholders_of_unit(unit: ET.Element, pattern: re.Pattern) -> None:
        """Replaces every placeholder (a match of "pattern") in the texts of the sources and targets of the unit by a <ph>.
        A placeholder in a target which is not contained in the source of its segment stays text, because XLIFF 2.0
        does not allow such a <ph>. Placeholders which already are <ph>-elements stay unchanged."""
        for segment in unit.findall(XliffHelper.qualified_name("segment")):
            source = segment.find(XliffHelper.qualified_name("source"))
            if source is None:
                continue
            XliffPlaceholders.__convert_placeholders_of_element(source, pattern, None)
            target = segment.find(XliffHelper.qualified_name("target"))
            if target is not None:
                XliffPlaceholders.__convert_placeholders_of_element(target, pattern, source)

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_text(element: ET.Element, source: ET.Element) -> str:
        """Returns the text of a source- or target-element in the syntax of the tool: every <ph> is replaced by the
        placeholder of the <ph> with the same id in "source" (for a source-element "source" is the element itself)."""
        placeholders = {placeholder.get("id"): placeholder.get("equiv") for placeholder in source.findall(XliffHelper.qualified_name("ph"))}
        result = element.text or ""
        for child in element:
            GeneralUtilities.assert_condition(child.tag == XliffHelper.qualified_name("ph"), f'The element "{child.tag}" is not supported in a text which has placeholders in the syntax of a tool.')
            placeholder_id = child.get("id")
            GeneralUtilities.assert_condition(placeholder_id in placeholders, f'The placeholder with the id "{placeholder_id}" is not contained in the source.')
            result = result + placeholders[placeholder_id] + (child.tail or "")
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def has_text_besides_inline_elements(element: ET.Element) -> bool:
        """Returns whether the element contains text which is not only whitespace outside of its inline-elements (for example
        a source which only consists of a placeholder has nothing to translate)."""
        return ((element.text or "") + "".join(child.tail or "" for child in element)).strip() != ""

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_text_with_tokens(source: ET.Element) -> str:
        """Returns the text of a source-element for a machine-translation: every inline-element (for example a <ph>) is
        replaced by a token (for example "{ph0}") which a machine-translation usually keeps, see set_text_from_tokens."""
        result = source.text or ""
        for index, child in enumerate(source):
            result = result + XliffPlaceholders.__get_token(index) + (child.tail or "")
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def set_text_from_tokens(target: ET.Element, text_with_tokens: str, source: ET.Element) -> None:
        """Sets the content of a target-element to a machine-translation of the result of get_text_with_tokens(source): every
        token is replaced by a copy of the inline-element of the source which it stands for.
        Every token of the source must be contained exactly once in the translation."""
        children = list(source)
        tokens = XliffPlaceholders.__token_pattern.findall(text_with_tokens)
        GeneralUtilities.assert_condition(sorted(tokens) == sorted(XliffPlaceholders.__get_token(index) for index in range(len(children))), "The translation does not contain every token of the source exactly once.")
        parts = XliffPlaceholders.__token_pattern.split(text_with_tokens)
        target.text = parts[0]
        for child in list(target):
            target.remove(child)
        for token, text in zip(tokens, parts[1:]):
            copy_of_child = copy.deepcopy(children[int(token[3:-1])])
            copy_of_child.tail = text
            target.append(copy_of_child)

    __token_pattern = re.compile(r"\{ph[0-9]+\}")

    @staticmethod
    def __get_token(index: int) -> str:
        return "{ph" + str(index) + "}"

    @staticmethod
    def __convert_placeholders_of_element(element: ET.Element, pattern: re.Pattern, source: ET.Element | None) -> None:
        """"source" is None if "element" is a source-element itself, otherwise the ids are taken from it."""
        placeholder_tag = XliffHelper.qualified_name("ph")
        existing_placeholders = [child for child in element if child.tag == placeholder_tag]
        used_ids = {placeholder.get("id") for placeholder in existing_placeholders}
        available_ids: dict[str, list[str]] = {}
        if source is not None:
            for placeholder in source.findall(placeholder_tag):
                if placeholder.get("id") not in used_ids:
                    available_ids.setdefault(placeholder.get("equiv"), []).append(placeholder.get("id"))

        pieces = [(element.text, None)] + [(child.tail, child) for child in element]
        element.text = None
        for child in list(element):
            element.remove(child)

        def append_text(text: str) -> None:
            if len(element) == 0:
                element.text = (element.text or "") + text
            else:
                element[-1].tail = (element[-1].tail or "") + text

        for text, child in pieces:
            if child is not None:
                child.tail = None
                element.append(child)
            position = 0
            for match in pattern.finditer(text or ""):
                append_text(text[position:match.start()])
                placeholder = match.group(0)
                placeholder_id = XliffPlaceholders.__get_id(placeholder, source, used_ids, available_ids)
                if placeholder_id is None:
                    append_text(placeholder)
                else:
                    used_ids.add(placeholder_id)
                    element.append(ET.Element(placeholder_tag, {"id": placeholder_id, "equiv": placeholder, "disp": placeholder}))
                position = match.end()
            append_text((text or "")[position:])
        if element.text == "":
            element.text = None

    @staticmethod
    def __get_id(placeholder: str, source: ET.Element | None, used_ids: set[str], available_ids: dict[str, list[str]]) -> str | None:
        if source is not None:
            ids = available_ids.get(placeholder, [])
            return ids.pop(0) if 0 < len(ids) else None
        number = 0
        while str(number) in used_ids:
            number = number + 1
        return str(number)
