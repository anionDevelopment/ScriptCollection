import xml.etree.ElementTree as ET


class XliffHelper:
    """Reusable helper-functions for XLIFF 2.0 files.

    The content of <source>-, <target>- and <note>-elements is text of the application, so whitespace in it is significant.
    Therefore these files must not be formatted by a general xml-formatter (which trims texts): write_xliff2_tree only
    indents the structural elements and writes the content of the text-elements exactly as it is."""

    Namespace = "urn:oasis:names:tc:xliff:document:2.0"

    # Marks a target which is not a translation but was filled in by the synchronization out of the fallback.
    FallbackSubState = "sc:fallback"

    __structural_elements = ("xliff", "file", "group", "unit", "notes", "segment", "ignorable")

    @staticmethod
    def qualified_name(local_name: str) -> str:
        return f"{{{XliffHelper.Namespace}}}{local_name}"

    @staticmethod
    def is_translated(segment: ET.Element) -> bool:
        return segment.get("state", "initial") != "initial"

    @staticmethod
    def is_filled_by_fallback(segment: ET.Element) -> bool:
        return not XliffHelper.is_translated(segment) and segment.get("subState") == XliffHelper.FallbackSubState

    @staticmethod
    def build_unit(unit_id: str, source: str, target: str | None) -> ET.Element:
        """An XLIFF <unit> with the given id and source-text; state="translated" with the given <target> if target is
        given, otherwise state="initial" without a <target>."""
        unit = ET.Element(XliffHelper.qualified_name("unit"), {"id": unit_id})
        segment = ET.SubElement(unit, XliffHelper.qualified_name("segment"))
        ET.SubElement(segment, XliffHelper.qualified_name("source")).text = source
        if target is None:
            segment.set("state", "initial")
        else:
            segment.set("state", "translated")
            ET.SubElement(segment, XliffHelper.qualified_name("target")).text = target
        return unit

    @staticmethod
    def write_xliff2_file(file: str, src_lang: str, trg_lang: str | None, file_id: str, original: str, units: list[ET.Element]) -> None:
        """(Over)writes an XLIFF 2.0 file at "file" from scratch, containing exactly the given units."""
        attributes = {"version": "2.0", "srcLang": src_lang}
        if trg_lang is not None:
            attributes["trgLang"] = trg_lang
        root = ET.Element(XliffHelper.qualified_name("xliff"), attributes)
        file_element = ET.SubElement(root, XliffHelper.qualified_name("file"), {"id": file_id, "original": original})
        for unit in units:
            file_element.append(unit)
        XliffHelper.write_xliff2_tree(file, root)

    @staticmethod
    def write_xliff2_tree(file: str, root: ET.Element) -> None:
        """Writes the XLIFF 2.0 document with the given root-element to "file" with LF-line-endings."""
        XliffHelper.__indent(root, 0)
        ET.register_namespace("", XliffHelper.Namespace)
        content = ET.tostring(root, xml_declaration=True, encoding="unicode")
        with open(file, "wb") as f:#binary mode guarantees LF line-endings regardless of the default line-ending of the operating-system.
            f.write((content.rstrip("\n") + "\n").encode("utf-8"))

    @staticmethod
    def read_units(file: str) -> list[ET.Element]:
        return ET.parse(file).getroot().findall(f".//{XliffHelper.qualified_name('unit')}")

    @staticmethod
    def __indent(element: ET.Element, depth: int) -> None:
        if element.tag.split("}")[-1] not in XliffHelper.__structural_elements:
            return
        children = list(element)
        if len(children) == 0:
            if element.text is not None and element.text.strip() == "":
                element.text = None
            return
        element.text = "\n" + "  " * (depth + 1)
        for child in children:
            XliffHelper.__indent(child, depth + 1)
            child.tail = "\n" + "  " * (depth + 1)
        children[-1].tail = "\n" + "  " * depth
