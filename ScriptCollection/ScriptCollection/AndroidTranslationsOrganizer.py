import os
import re
import xml.etree.ElementTree as ET
from .AndroidStringResources import AndroidStringResources, AndroidText, AndroidTextResource
from .GeneralUtilities import GeneralUtilities
from .SCLog import LogLevel
from .ScriptCollectionCore import ScriptCollectionCore
from .XliffHelper import XliffHelper
from .XliffPlaceholders import XliffPlaceholders


class AndroidTranslationsOrganizer:
    """Synchronizes the text-resources of an android-app with XLIFF 2.0 files (messages(.culture).xlf).

    The default-resources ("res/values") are the source of truth for which texts exist and for the english texts. The
    XLIFF-files are the source of truth for the translations: the text-resources of the localized values-folders are
    generated out of them, so every manual change there is lost. Only when the XLIFF-file of a culture is created, it
    takes over the translations which already exist in the resources.

    Android itself selects a text in the order "<language>-<region>", "<language>", default, which is the required
    fallback. Because it selects plurals and arrays only as a whole, their untranslated items are filled with the
    translation of the language (and otherwise with the english text)."""

    BaseLanguage = "en"

    __file_id = "android"
    __original = "src/main/res/values"
    __available_cultures_file = "available_cultures.xml"

    __culture_pattern = re.compile(r"^(?P<language>[a-z]{2,3})(-(?P<script>[A-Z][a-z]{3}))?(-(?P<region>[A-Z]{2}|[0-9]{3}))?$")

    # Android uses the withdrawn ISO-639-codes of these languages in the names of resource-folders.
    __android_language_codes = {"he": "iw", "id": "in", "yi": "ji"}

    # "car" is the only qualifier of three letters which is not a language.
    __locale_qualifier_pattern = re.compile(r"^(b\+.+|(?!car$)[a-z]{2,3})$")

    __format_specifier_pattern = re.compile(r"%(?:(?P<position>[0-9]+)\$)?[-#+0,(<]*[0-9]*(?:\.[0-9]+)?(?P<conversion>[a-zA-Z%])")

    # The placeholders of a text which are a <ph> in the XLIFF-files: the format-specifiers and, in a text with markup, its tags.
    __placeholder_pattern = __format_specifier_pattern
    __placeholder_pattern_of_text_with_markup = re.compile(__format_specifier_pattern.pattern + r"|<[^<>]+>")

    def organize_translations(self, sc: ScriptCollectionCore, res_folder: str, xlf_folder: str, cultures: list[str]) -> dict[str, dict[int, float]]:
        """"cultures" are the available cultures, for example ["en", "de", "de-AT"].
        Returns the translation-state-statistics, see ScriptCollectionCore.sync_xlf2_files."""
        self.__assert_cultures_are_valid(cultures)
        translated_cultures = sorted(culture for culture in cultures if culture != self.BaseLanguage)
        GeneralUtilities.assert_condition(0 < len(translated_cultures), "At least one culture besides \"en\" is required.")
        default_folder = os.path.join(res_folder, "values")
        GeneralUtilities.assert_folder_exists(default_folder)
        GeneralUtilities.ensure_directory_exists(xlf_folder)
        self.__assert_no_translations_get_lost(res_folder, xlf_folder, translated_cultures)

        default_resources = AndroidStringResources.read_folder(default_folder)
        self.__write_base_file(xlf_folder, default_resources)
        self.__create_missing_files(res_folder, xlf_folder, translated_cultures, default_resources)
        self.__convert_placeholders_of_files(xlf_folder, translated_cultures, default_resources)
        statistics = sc.sync_xlf2_files("messages", translated_cultures, xlf_folder)

        self.__write_translations_to_resources(sc, res_folder, xlf_folder, translated_cultures, default_resources)
        AndroidStringResources.write_available_cultures(os.path.join(default_folder, self.__available_cultures_file), sorted(cultures))
        return statistics

    def __assert_cultures_are_valid(self, cultures: list[str]) -> None:
        GeneralUtilities.assert_condition(self.BaseLanguage in cultures, "The list of cultures must contain \"en\" (the fallback-language).")
        GeneralUtilities.assert_condition(len(cultures) == len(set(cultures)), "The list of cultures contains duplicates.")
        for culture in cultures:
            match = self.__culture_pattern.match(culture)
            GeneralUtilities.assert_condition(match is not None, f'"{culture}" is not a valid culture.')
            language = match.group("language")
            GeneralUtilities.assert_condition(language in cultures, f"The list of cultures contains \"{culture}\" but not its language \"{language}\".")

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_resource_folder_name(culture: str) -> str:
        """Returns the name of the values-folder of the given culture, for example "values-de-rAT" for "de-AT"."""
        parts = culture.split("-")
        language = AndroidTranslationsOrganizer.__android_language_codes.get(parts[0], parts[0])
        if len(parts) == 1:
            return f"values-{language}"
        if len(parts) == 2 and len(parts[1]) == 2:
            return f"values-{language}-r{parts[1]}"
        return "values-b+" + "+".join([parts[0]] + parts[1:])

    def __get_localized_folders(self, res_folder: str) -> list[str]:
        result: list[str] = []
        for name in sorted(os.listdir(res_folder)):
            qualifiers = name.split("-")
            if qualifiers[0] != "values":
                continue
            qualifiers = [qualifier for qualifier in qualifiers[1:] if not re.match(r"^(mcc|mnc)[0-9]+$", qualifier)]
            if 0 < len(qualifiers) and self.__locale_qualifier_pattern.match(qualifiers[0]):
                result.append(name)
        return result

    def __assert_no_translations_get_lost(self, res_folder: str, xlf_folder: str, cultures: list[str]) -> None:
        expected_files = ["messages.xlf"] + [f"messages.{culture}.xlf" for culture in cultures]
        for filename in os.listdir(xlf_folder):
            GeneralUtilities.assert_condition(not filename.endswith(".xlf") or filename in expected_files, f'"{filename}" exists in "{xlf_folder}" but its culture is not in the list of available cultures.')
        expected_folders = [self.get_resource_folder_name(culture) for culture in cultures]
        for folder in self.__get_localized_folders(res_folder):
            if folder not in expected_folders:
                GeneralUtilities.assert_condition(len(AndroidStringResources.read_folder(os.path.join(res_folder, folder))) == 0, f'"{folder}" contains translations but its culture is not in the list of available cultures. Add the culture or remove the folder.')

    def __get_unit_id(self, resource: AndroidTextResource, key) -> str:
        if resource.kind == "string":
            return f"string.{resource.name}"
        return f"{resource.kind}.{resource.name}.{key}"

    def __get_source_texts(self, resource: AndroidTextResource) -> dict:
        """Every language-file has the same units, but languages need different plural-quantities. Therefore a plural has
        a unit for every quantity; the source of a quantity which english does not have is the one of "other"."""
        if resource.kind != "plurals":
            return resource.texts
        GeneralUtilities.assert_condition("other" in resource.texts, f'The plural "{resource.name}" has no item for the quantity "other".')
        return {quantity: resource.texts.get(quantity, resource.texts["other"]) for quantity in AndroidStringResources.PluralQuantities}

    def __get_placeholder_pattern(self, text: AndroidText) -> re.Pattern:
        return self.__placeholder_pattern_of_text_with_markup if text.has_markup else self.__placeholder_pattern

    def __build_units(self, default_resources: dict[str, list[AndroidTextResource]], translations: dict[str, str]) -> list[ET.Element]:
        units: list[ET.Element] = []
        for resources in default_resources.values():
            for resource in resources:
                for key, text in self.__get_source_texts(resource).items():
                    unit_id = self.__get_unit_id(resource, key)
                    unit = XliffHelper.build_unit(unit_id, text.value, translations.get(unit_id))
                    XliffPlaceholders.convert_placeholders_of_unit(unit, self.__get_placeholder_pattern(text))
                    units.append(unit)
        return units

    def __convert_placeholders_of_files(self, xlf_folder: str, cultures: list[str], default_resources: dict[str, list[AndroidTextResource]]) -> None:
        """Converts the placeholders which are still text in the XLIFF-files of the cultures (for example in a file of an older
        version of ScriptCollection) into <ph>-elements, so that the sync does not consider their sources as changed."""
        patterns = {self.__get_unit_id(resource, key): self.__get_placeholder_pattern(text) for resources in default_resources.values() for resource in resources for key, text in self.__get_source_texts(resource).items()}
        for culture in cultures:
            xlf_file = os.path.join(xlf_folder, f"messages.{culture}.xlf")
            root = ET.parse(xlf_file).getroot()
            for unit in root.iter(XliffHelper.qualified_name("unit")):
                if unit.get("id") in patterns:
                    XliffPlaceholders.convert_placeholders_of_unit(unit, patterns[unit.get("id")])
            XliffHelper.write_xliff2_tree(xlf_file, root)

    def __write_base_file(self, xlf_folder: str, default_resources: dict[str, list[AndroidTextResource]]) -> None:
        units = self.__build_units(default_resources, {})
        ids = [unit.get("id") for unit in units]
        GeneralUtilities.assert_condition(len(ids) == len(set(ids)), "A text-resource is defined more than once in the default-resources.")
        XliffHelper.write_xliff2_file(os.path.join(xlf_folder, "messages.xlf"), self.BaseLanguage, None, self.__file_id, self.__original, units)

    def __create_missing_files(self, res_folder: str, xlf_folder: str, cultures: list[str], default_resources: dict[str, list[AndroidTextResource]]) -> None:
        for culture in cultures:
            xlf_file = os.path.join(xlf_folder, f"messages.{culture}.xlf")
            if os.path.isfile(xlf_file):
                continue
            existing: dict[str, str] = {}
            localized_folder = os.path.join(res_folder, self.get_resource_folder_name(culture))
            for resources in AndroidStringResources.read_folder(localized_folder).values():
                for resource in resources:
                    for key, text in resource.texts.items():
                        existing[self.__get_unit_id(resource, key)] = text.value
            units = self.__build_units(default_resources, existing)
            XliffHelper.write_xliff2_file(xlf_file, self.BaseLanguage, culture, self.__file_id, self.__original, units)

    def __read_targets(self, xlf_file: str) -> dict[str, tuple[str, str]]:
        """Returns the translation and its state for every unit which has one. A target which was filled by the fallback is not
        a translation: android applies the same fallback itself, so it is not written into the resources."""
        result: dict[str, tuple[str, str]] = {}
        for unit in XliffHelper.read_units(xlf_file):
            segment = unit.find(XliffHelper.qualified_name("segment"))
            target: ET.Element = segment.find(XliffHelper.qualified_name("target"))
            if target is None or XliffHelper.is_filled_by_fallback(segment):
                continue
            translation = XliffPlaceholders.get_text(target, segment.find(XliffHelper.qualified_name("source")))
            if translation:
                result[unit.get("id")] = (translation, segment.get("state", "initial"))
        return result

    def __get_format_arguments(self, text: str) -> dict[int, str]:
        result: dict[int, str] = {}
        next_position = 1
        for match in self.__format_specifier_pattern.finditer(text):
            if match.group("conversion") in ("%", "n"):
                continue
            if match.group("position") is None:
                position = next_position
                next_position = next_position + 1
            else:
                position = int(match.group("position"))
            result[position] = match.group("conversion")
        return result

    def __is_compatible(self, translation: str, arguments: dict[int, str]) -> bool:
        """A text is only formatted by the app if it takes arguments. In this case every "%" of the translation has to
        belong to a valid specifier (a machine-translation can for example turn "%s" into "% s")."""
        if not self.__get_format_arguments(translation).items() <= arguments.items():
            return False
        return len(arguments) == 0 or "%" not in self.__format_specifier_pattern.sub("", translation)

    def __read_valid_translations(self, sc: ScriptCollectionCore, xlf_file: str, default_resources: dict[str, list[AndroidTextResource]]) -> dict[str, str]:
        """A translation which requires format-arguments the english text does not have would crash the app. If it is
        outdated (state "initial": the english text was changed afterwards) it is not used, otherwise this is an error."""
        targets = self.__read_targets(xlf_file)
        result: dict[str, str] = {}
        for resources in default_resources.values():
            for resource in resources:
                source_texts = self.__get_source_texts(resource)
                for key in source_texts:
                    unit_id = self.__get_unit_id(resource, key)
                    if unit_id not in targets:
                        continue
                    translation, state = targets[unit_id]
                    if resource.formatted:
                        # the items of a plural take the same arguments, but not every item has to use all of them.
                        sources = source_texts.values() if resource.kind == "plurals" else [source_texts[key]]
                        arguments: dict[int, str] = {}
                        for source in sources:
                            arguments.update(self.__get_format_arguments(source.value))
                        if not self.__is_compatible(translation, arguments):
                            message = f'The format-arguments of the translation of "{unit_id}" in "{xlf_file}" do not match the ones of the english text.'
                            GeneralUtilities.assert_condition(state == "initial", message)
                            sc.log.log(message + " It is outdated and therefore not used.", LogLevel.Warning)
                            continue
                    result[unit_id] = translation
        return result

    def __translate_resource(self, resource: AndroidTextResource, translations: dict[str, str], language_translations: dict[str, str]) -> AndroidTextResource | None:
        source_texts = self.__get_source_texts(resource)
        if not any(self.__get_unit_id(resource, key) in translations for key in source_texts):
            return None
        texts: dict = {}
        for key, source in source_texts.items():
            unit_id = self.__get_unit_id(resource, key)
            translation = translations.get(unit_id, language_translations.get(unit_id))
            if translation is None:
                if resource.kind == "plurals" and key not in resource.texts:
                    continue
                translation = source.value
            texts[key] = AndroidText(translation, source.has_markup)
        return AndroidTextResource(resource.kind, resource.name, resource.formatted, texts)

    def __write_translations_to_resources(self, sc: ScriptCollectionCore, res_folder: str, xlf_folder: str, cultures: list[str], default_resources: dict[str, list[AndroidTextResource]]) -> None:
        translations = {culture: self.__read_valid_translations(sc, os.path.join(xlf_folder, f"messages.{culture}.xlf"), default_resources) for culture in cultures}
        written_files: set[str] = set()
        for culture in cultures:
            language = culture.split("-")[0]
            language_translations = translations.get(language, {}) if language != culture else {}
            localized_folder = os.path.join(res_folder, self.get_resource_folder_name(culture))
            for filename, resources in default_resources.items():
                translated = [self.__translate_resource(resource, translations[culture], language_translations) for resource in resources]
                translated = [resource for resource in translated if resource is not None]
                if 0 < len(translated):
                    GeneralUtilities.ensure_directory_exists(localized_folder)
                    file = os.path.join(localized_folder, filename)
                    AndroidStringResources.write_file(file, translated)
                    written_files.add(file)
        for folder_name in self.__get_localized_folders(res_folder):
            folder = os.path.join(res_folder, folder_name)
            for filename in sorted(os.listdir(folder)):
                file = os.path.join(folder, filename)
                if filename.endswith(".xml") and file not in written_files:
                    AndroidStringResources.remove_text_resources(file)
            if len(os.listdir(folder)) == 0:
                os.rmdir(folder)
