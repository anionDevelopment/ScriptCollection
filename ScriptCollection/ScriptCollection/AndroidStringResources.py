import os
import re
from xml.sax.saxutils import escape
from lxml import etree
from .GeneralUtilities import GeneralUtilities


class AndroidText:
    """One text of an android-resource.

    "value" is the text the way it is translated: for a plain text it is the text which the app displays (the escaping
    and the whitespace-rules of android-resources are already applied), for a text with markup (for example "<b>") it is
    the unchanged inner xml of the resource, because markup and escaping can not be separated without changing it."""

    def __init__(self, value: str, has_markup: bool):
        self.value: str = value
        self.has_markup: bool = has_markup


class AndroidTextResource:
    """A "string"-, "plurals"- or "string-array"-resource. The keys of "texts" are None for a string, the quantity for a
    plural and the index for an array."""

    def __init__(self, kind: str, name: str, formatted: bool, texts: dict):
        self.kind: str = kind
        self.name: str = name
        self.formatted: bool = formatted
        self.texts: dict = texts


class AndroidStringResources:
    """Reads and writes the text-resources in the values-folders of an android-app."""

    TextResourceKinds = ("string", "plurals", "string-array")

    PluralQuantities = ("zero", "one", "two", "few", "many", "other")

    __xliff_namespace = "urn:oasis:names:tc:xliff:document:1.2"

    __resource_reference_pattern = re.compile(r"^[@?]([a-zA-Z0-9_.]+:)?[a-zA-Z]+/[a-zA-Z0-9_.]+$")

    __escape_sequences = {"n": "\n", "t": "\t"}

    __whitespace = " \t\r\n"

    __header = '<?xml version="1.0" encoding="utf-8"?>\n<!-- This file is generated out of the translations in "Other/Resources/Translations". Do not modify. -->\n'

    @staticmethod
    @GeneralUtilities.check_arguments
    def decode(raw: str) -> str:
        """Returns the text which android displays for the given content of a resource: whitespace outside of quotes is
        collapsed and trimmed, quotes are removed and escape-sequences are resolved."""
        characters: list[tuple[str, bool]] = []#character and whether it is protected against trimming
        quoted = False
        index = 0
        while index < len(raw):
            character = raw[index]
            if character == "\\" and index + 1 < len(raw):
                following = raw[index + 1]
                if following == "u" and re.match(r"^[0-9a-fA-F]{4}$", raw[index + 2:index + 6]):
                    characters.append((chr(int(raw[index + 2:index + 6], 16)), True))
                    index = index + 6
                    continue
                characters.append((AndroidStringResources.__escape_sequences.get(following, following), True))
                index = index + 2
                continue
            if character == '"':
                quoted = not quoted
            elif quoted or character not in AndroidStringResources.__whitespace:
                characters.append((character, quoted))
            elif len(characters) == 0 or characters[-1] != (" ", False):
                characters.append((" ", False))
            index = index + 1
        while 0 < len(characters) and characters[0] == (" ", False):
            characters.pop(0)
        while 0 < len(characters) and characters[-1] == (" ", False):
            characters.pop()
        return "".join(character for character, _ in characters)

    @staticmethod
    @GeneralUtilities.check_arguments
    def encode(text: str) -> str:
        """Returns the content of a resource for which android displays exactly the given text (without the xml-escaping)."""
        result = text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t").replace("\r", "")
        if result.startswith("@") or result.startswith("?"):
            result = "\\" + result
        if result.startswith(" ") or result.endswith(" ") or "  " in result:
            result = f'"{result}"'
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def read_folder(values_folder: str) -> dict[str, list[AndroidTextResource]]:
        """Returns the translatable text-resources of every xml-file of the given values-folder, sorted by filename.
        Resources which are marked as not translatable and references to other resources are not contained."""
        result: dict[str, list[AndroidTextResource]] = {}
        if not os.path.isdir(values_folder):
            return result
        for filename in sorted(os.listdir(values_folder)):
            if not filename.endswith(".xml"):
                continue
            resources = AndroidStringResources.__read_file(os.path.join(values_folder, filename))
            if 0 < len(resources):
                result[filename] = resources
        return result

    @staticmethod
    def __parse(file: str) -> etree._ElementTree:
        return etree.parse(file, etree.XMLParser(resolve_entities=False, no_network=True))

    @staticmethod
    def __read_file(file: str) -> list[AndroidTextResource]:
        result: list[AndroidTextResource] = []
        for element in AndroidStringResources.__parse(file).getroot():
            if element.tag not in AndroidStringResources.TextResourceKinds or element.get("translatable") == "false":
                continue
            GeneralUtilities.assert_condition(element.get("product") is None, f'Resources with a "product"-attribute are not supported ("{element.get("name")}" in "{file}").')
            texts: dict = {}
            if element.tag == "string":
                texts[None] = AndroidStringResources.__read_text(element)
            elif element.tag == "plurals":
                for item in element.findall("item"):
                    texts[item.get("quantity")] = AndroidStringResources.__read_text(item)
            else:
                for position, item in enumerate(element.findall("item")):
                    texts[position] = AndroidStringResources.__read_text(item)
            if all(AndroidStringResources.__resource_reference_pattern.match(text.value) for text in texts.values()):
                continue
            result.append(AndroidTextResource(element.tag, element.get("name"), element.get("formatted") != "false", texts))
        return result

    @staticmethod
    def __read_text(element: etree._Element) -> AndroidText:
        children = [child for child in element if isinstance(child.tag, str)]
        if len(children) == 0:
            return AndroidText(AndroidStringResources.decode("".join(element.itertext())), False)
        content = escape(element.text or "") + "".join(etree.tostring(child, encoding="unicode", with_tail=True) for child in element)
        content = content.replace(f' xmlns:xliff="{AndroidStringResources.__xliff_namespace}"', "")
        return AndroidText(content.strip(), True)

    @staticmethod
    @GeneralUtilities.check_arguments
    def write_file(file: str, resources: list[AndroidTextResource]) -> None:
        lines: list[str] = []
        for resource in resources:
            attributes = f'name="{resource.name}"' if resource.formatted else f'name="{resource.name}" formatted="false"'
            if resource.kind == "string":
                lines.append(f"    <string {attributes}>{AndroidStringResources.__serialize_text(resource.name, resource.texts[None])}</string>")
                continue
            lines.append(f"    <{resource.kind} {attributes}>")
            for key, text in resource.texts.items():
                item_attributes = f' quantity="{key}"' if resource.kind == "plurals" else ""
                lines.append(f"        <item{item_attributes}>{AndroidStringResources.__serialize_text(resource.name, text)}</item>")
            lines.append(f"    </{resource.kind}>")
        content = "\n".join(lines)
        namespace = f' xmlns:xliff="{AndroidStringResources.__xliff_namespace}"' if "<xliff:" in content else ""
        AndroidStringResources.__write_text(file, f"{AndroidStringResources.__header}<resources{namespace}>\n{content}\n</resources>\n")

    @staticmethod
    def __serialize_text(name: str, text: AndroidText) -> str:
        if not text.has_markup:
            return escape(AndroidStringResources.encode(text.value))
        try:
            etree.fromstring(f'<resources xmlns:xliff="{AndroidStringResources.__xliff_namespace}">{text.value}</resources>')
        except etree.XMLSyntaxError as exception:
            raise ValueError(f'The translation "{text.value}" of the resource "{name}" contains invalid markup: {exception}') from exception
        return text.value

    @staticmethod
    @GeneralUtilities.check_arguments
    def write_available_cultures(file: str, cultures: list[str]) -> None:
        """Writes the resource which the app uses to offer the available cultures for selection."""
        items = "".join(f"        <item>{culture}</item>\n" for culture in cultures)
        header = AndroidStringResources.__header.replace('out of the translations in "Other/Resources/Translations"', "by Other/CommonTasks.py")
        AndroidStringResources.__write_text(file, f'{header}<resources>\n    <string-array name="available_cultures" translatable="false">\n{items}    </string-array>\n</resources>\n')

    @staticmethod
    @GeneralUtilities.check_arguments
    def remove_text_resources(file: str) -> None:
        """Removes every text-resource from the given file and removes the file if nothing remains in it."""
        tree = AndroidStringResources.__parse(file)
        root = tree.getroot()
        text_resources = [element for element in root if element.tag in AndroidStringResources.TextResourceKinds]
        if len(text_resources) == 0:
            return
        for element in text_resources:
            root.remove(element)
        if any(isinstance(element.tag, str) for element in root):
            AndroidStringResources.__write_text(file, etree.tostring(tree, xml_declaration=True, encoding="utf-8").decode("utf-8") + "\n")
        else:
            os.remove(file)

    @staticmethod
    def __write_text(file: str, content: str) -> None:
        with open(file, "wb") as f:#binary mode guarantees LF line-endings regardless of the default line-ending of the operating-system.
            f.write(content.encode("utf-8"))
