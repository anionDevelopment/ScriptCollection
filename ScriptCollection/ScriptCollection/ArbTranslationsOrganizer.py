import json
import os
import re
import xml.etree.ElementTree as ET
from .GeneralUtilities import GeneralUtilities
from .ScriptCollectionCore import ScriptCollectionCore
from .XliffHelper import XliffHelper
from .XliffPlaceholders import XliffPlaceholders


class ARBTranslationHelper:
    """Reusable helper-functions for interacting with a Flutter-codeunit's ARB translation-files
    (lib/l10n/app_<locale>.arb) and with the XLIFF 2.0 files (Other/Resources/Translations/messages(.language).xlf)
    used to synchronize them. See ArbTranslationsOrganizer for the algorithm these are used by.
    """

    FileId = "flutterl10n"
    Original = "app_en.arb"

    # A placeholder of an arb-message (for example "{name}"), which is a <ph> in the XLIFF-files.
    PlaceholderPattern = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")

    @staticmethod
    def build_unit(key: str, value: str, translation: str | None) -> ET.Element:
        """An XLIFF <unit> for an arb-message, see XliffHelper.build_unit, whose placeholders are <ph>-elements."""
        unit = XliffHelper.build_unit(key, value, translation)
        XliffPlaceholders.convert_placeholders_of_unit(unit, ARBTranslationHelper.PlaceholderPattern)
        return unit

    @staticmethod
    def convert_placeholders_of_file(xlf_file: str) -> None:
        """Converts the placeholders which are still text in the XLIFF-file (for example in a file of an older version of
        ScriptCollection) into <ph>-elements."""
        root = ET.parse(xlf_file).getroot()
        for unit in root.iter(XliffHelper.qualified_name("unit")):
            XliffPlaceholders.convert_placeholders_of_unit(unit, ARBTranslationHelper.PlaceholderPattern)
        XliffHelper.write_xliff2_tree(xlf_file, root)

    @staticmethod
    def arb_file_path(arb_folder: str, language: str) -> str:
        # ARB-files use Dart's/Flutter's own locale-notation (underscore, e.g. "de_CH"), unlike the XLIFF-files below
        # (hyphen, e.g. "de-CH"), matching how ConSurvFrontend's messages.<language>.xlf are already named.
        return os.path.join(arb_folder, f"app_{language.replace('-', '_')}.arb")

    @staticmethod
    def base_xlf_file_path(xlf_folder: str) -> str:
        return os.path.join(xlf_folder, "messages.xlf")

    @staticmethod
    def xlf_file_path(xlf_folder: str, language: str) -> str:
        return os.path.join(xlf_folder, f"messages.{language}.xlf")

    @staticmethod
    def read_arb_messages(arb_file: str) -> dict[str, str]:
        """The message key/value pairs of an arb-file, skipping the "@@locale"-entry and any "@key"-metadata-entries.
        Returns an empty dict if the file does not exist."""
        if not os.path.isfile(arb_file):
            return {}
        with open(arb_file, "r", encoding="utf-8") as f:
            content: dict = json.load(f)
        return {key: value for key, value in content.items() if not key.startswith("@")}

    @staticmethod
    def write_arb_messages(arb_file: str, language: str, template_keys: list[str], messages: dict[str, str]) -> None:
        """Writes an arb-file containing "@@locale" plus one entry per key of template_keys which has a value in
        messages (in that same order, so the file stays diffable against the template arb-file, and so a message-key
        which is not part of template_keys is dropped)."""
        content = {"@@locale": language.replace("-", "_")}
        for key in template_keys:
            if key in messages:
                content[key] = messages[key]
        with open(arb_file, "w", encoding="utf-8", newline="\n") as f:#newline="\n": arb-files use LF line-endings; without this, Python would translate "\n" to the OS default (CRLF on Windows).
            json.dump(content, f, ensure_ascii=False, indent=2)
            f.write("\n")

    @classmethod
    def read_effective_messages(cls, xlf_file: str) -> dict[str, str]:
        """For every <unit> of an XLIFF-file: its <target>-text if its segment has one, otherwise its <source>-text
        (i.e. the value this message currently effectively has, translated or not), with the placeholders in the syntax
        of arb-files. Returns an empty dict if the file does not exist yet."""
        if not os.path.isfile(xlf_file):
            return {}
        ns = {"x": XliffHelper.Namespace}
        messages: dict[str, str] = {}
        for unit in XliffHelper.read_units(xlf_file):
            segment = unit.find("x:segment", ns)
            if segment is None:
                continue
            target = segment.find("x:target", ns)
            source = segment.find("x:source", ns)
            if source is None:
                continue
            target_text = None if target is None else XliffPlaceholders.get_text(target, source)
            messages[unit.get("id")] = target_text if target_text else XliffPlaceholders.get_text(source, source)
        return messages


class ArbTranslationsOrganizer:
    """Synchronizes a codeunit's ARB translation-files (lib/l10n/app_<locale>.arb) with XLIFF 2.0 files
    (messages(.language).xlf), so both stay consistent. This type makes no assumption about which kind of codeunit
    calls it or where its files live within that codeunit - it only operates on the given, already-resolved
    "arb_folder"/"xlf_folder" paths and the given ScriptCollectionCore instance (used for the actual xlf-sync, see
    ScriptCollectionCore.sync_xlf2_files); a caller like TFCPS_CodeUnitSpecific_Flutter_Functions.organize_translations()
    resolves those paths from its own codeunit-folder-conventions first.
    """

    BaseLanguage="en"#"en" means en-US; this is also why "en-GB" is allowed to be contained in "languages" further down.

    def organize_translations(self,sc:ScriptCollectionCore,arb_folder:str,xlf_folder:str,languages:list[str])->dict[str,dict[int,float]]:#languages look like ["fr","de","es","de-CH","en-GB"]; "en" is not contained because en is always the default language.
        #after this function all texts in the arb files should be in the xlf files, and all texts in the xlf files should be in the arb files. see algorithm below
        #in general: arb_en.arb is the source of the truth regarding to which texts exist and the source of truth for the english texts.
        #arb-files and xlf-files of languages which are not contained in languages (except the base-language) are deleted.
        #returns the translation-state-statistics of the xlf-files (not of the arb-files), see ScriptCollectionCore.sync_xlf2_files.
        GeneralUtilities.assert_folder_exists(arb_folder)
        GeneralUtilities.ensure_directory_exists(xlf_folder)

        self.__remove_arb_files_of_obsolete_languages(arb_folder,languages)
        self.__ensure_arb_files_exist(arb_folder,languages)
        self.__ensure_xlf_files_exist(arb_folder,xlf_folder,languages)
        self.__clean_up_arb_files(arb_folder,languages)
        self.__write_arb_entries_to_xlf_files(arb_folder,xlf_folder)
        statistics=self.__sync_xlf_files(sc,xlf_folder,languages)
        self.__sync_xlf_files_to_arb_files(arb_folder,xlf_folder,languages)
        return statistics

    def __remove_arb_files_of_obsolete_languages(self,arb_folder:str,languages:list[str]):
        #after this function in arb_folder should be no arb-file of a language which is not contained in languages (the base-language is always kept). such a file would otherwise stay as translation which is not maintained anymore and flutter would still offer the language.
        file_pattern=re.compile(r"^app_([A-Za-z]{2,3}(?:_[A-Za-z0-9]+)*)\.arb$")
        for filename in os.listdir(arb_folder):
            match=file_pattern.match(filename)
            if match is None:
                continue
            language=match.group(1).replace("_","-")
            arb_file=os.path.join(arb_folder,filename)
            if language!=self.BaseLanguage and language not in languages and os.path.isfile(arb_file):
                GeneralUtilities.ensure_file_does_not_exist(arb_file)

    def __ensure_arb_files_exist(self,arb_folder:str,languages:list[str]):
        #after this function in arb_folder should be an arb-file for each language in languages. create the file if it does not already exist.
        for language in languages:
            arb_file=ARBTranslationHelper.arb_file_path(arb_folder,language)
            if not os.path.isfile(arb_file):
                ARBTranslationHelper.write_arb_messages(arb_file,language,[],{})

    def __ensure_xlf_files_exist(self,arb_folder:str,xlf_folder:str,languages:list[str]):
        #after this function in xlf_folder should be a xlf-file for each language in languages. create the file if it does not already exist.
        #a newly created file is bootstrapped from the language's current arb-translations (not left empty/untranslated), so translation-work already done directly in the arb-file (as it is right now for de/fr/es) is not discarded once that language starts taking part in the xlf-side of the sync.
        english_messages=ARBTranslationHelper.read_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,self.BaseLanguage))
        for language in languages:
            xlf_file=ARBTranslationHelper.xlf_file_path(xlf_folder,language)
            if os.path.isfile(xlf_file):
                continue
            arb_messages=ARBTranslationHelper.read_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,language))
            units=[ARBTranslationHelper.build_unit(key,value,arb_messages.get(key)) for key,value in english_messages.items()]
            XliffHelper.write_xliff2_file(xlf_file,self.BaseLanguage,language,ARBTranslationHelper.FileId,ARBTranslationHelper.Original,units)

    def __clean_up_arb_files(self,arb_folder:str,languages:list[str]):
        #after this function all arb files should only contain message-keys which are contained in app_en.arb. (texts which are not in app_en.arb anymore should be removed in the other arb files)
        template_keys=list(ARBTranslationHelper.read_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,self.BaseLanguage)).keys())
        for language in languages:
            arb_file=ARBTranslationHelper.arb_file_path(arb_folder,language)
            ARBTranslationHelper.write_arb_messages(arb_file,language,template_keys,ARBTranslationHelper.read_arb_messages(arb_file))

    def __write_arb_entries_to_xlf_files(self,arb_folder:str,xlf_folder:str):
        #after this function all texts from arb_en.arb should be in messages.xlf (do not touch other files than these two in the other steps) replace the entire message content of all entries in xlf. arb_en.arb defines all "true" entries and this is the only source of truth. so messages.xlf should contain these and only these entries. simple algorithm: remove the entire content from messages.xlf, then for each entry in arb_en.arb create a new entry in messages.xlf with the same message-key and the same message-value.
        english_messages=ARBTranslationHelper.read_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,self.BaseLanguage))
        units=[ARBTranslationHelper.build_unit(key,value,None) for key,value in english_messages.items()]
        XliffHelper.write_xliff2_file(ARBTranslationHelper.base_xlf_file_path(xlf_folder),self.BaseLanguage,None,ARBTranslationHelper.FileId,ARBTranslationHelper.Original,units)

    def __sync_xlf_files(self,sc:ScriptCollectionCore,xlf_folder:str,languages:list[str])->dict[str,dict[int,float]]:
        #sync xlf-files. after this function the xlf files should be synchronized in that way that all xlf-files do have all values, does not matter if translated or untranslated (even if the xlf file for other languages than english should state it if a text is not translated in the usual way it is stated in xlf files). also ensure that the messages.<language>.xlf files do not have message-keys which are not contained in messages.xlf
        for language in languages:
            ARBTranslationHelper.convert_placeholders_of_file(ARBTranslationHelper.xlf_file_path(xlf_folder,language))
        return sc.sync_xlf2_files("messages",languages,xlf_folder)

    def __sync_xlf_files_to_arb_files(self,arb_folder:str,xlf_folder:str,languages:list[str]):
        #for each "messages.<language>.xlf"-xlf-file (means: for all xlf files other than messages.xlf): for each message-key: write the message-value to the corresponding arb-file in arb_folder. overwrite any existing value in the corresponding arb-file.
        template_keys=list(ARBTranslationHelper.read_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,self.BaseLanguage)).keys())
        for language in languages:
            effective_messages=ARBTranslationHelper.read_effective_messages(ARBTranslationHelper.xlf_file_path(xlf_folder,language))
            ARBTranslationHelper.write_arb_messages(ARBTranslationHelper.arb_file_path(arb_folder,language),language,template_keys,effective_messages)
