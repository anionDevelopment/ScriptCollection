import re
from collections import Counter


class TranslationPlaceholders:
    """The placeholders of a text are the parts which the application replaces at runtime, so a translation has to
    contain exactly the same placeholders as the text it translates. Supported are format-specifiers (for example
    "%s" or "%1$s", used by Android) and named arguments (for example "{name}", used by Flutter).

    A machine-translation can damage them (for example "%1$s" becomes "%1$", "%s" becomes "% s" or the word for
    "percent", or "{name}" gets translated), which lets the application show a wrong text or even crash."""

    __format_specifier_pattern = re.compile(r"%(?:[0-9]+\$)?[-#+0,(<]*[0-9]*(?:\.[0-9]+)?[a-zA-Z%]")
    __named_argument_pattern = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")

    @staticmethod
    def get_placeholders(text: str) -> Counter[str]:
        """Returns every placeholder of the text together with the number of its occurrences.
        "%%" is no placeholder (it is the escaped "%") and is therefore not contained."""
        result: Counter[str] = Counter()
        for match in TranslationPlaceholders.__format_specifier_pattern.finditer(text):
            if match.group(0) != "%%":
                result[match.group(0)] += 1
        for match in TranslationPlaceholders.__named_argument_pattern.finditer(text):
            result[match.group(0)] += 1
        return result

    @staticmethod
    def translation_keeps_placeholders(source: str, translation: str) -> bool:
        """Returns whether the translation contains exactly the placeholders of the source.
        If the source contains format-specifiers then the translation must not contain more "%"-characters outside of
        format-specifiers than the source does, because such a "%" is the remainder of a damaged format-specifier
        (for example "% s") which would let the formatting fail."""
        if TranslationPlaceholders.get_placeholders(source) != TranslationPlaceholders.get_placeholders(translation):
            return False
        if not any(match.group(0) != "%%" for match in TranslationPlaceholders.__format_specifier_pattern.finditer(source)):
            return True
        return TranslationPlaceholders.__count_percent_signs_outside_of_format_specifiers(translation) <= TranslationPlaceholders.__count_percent_signs_outside_of_format_specifiers(source)

    @staticmethod
    def __count_percent_signs_outside_of_format_specifiers(text: str) -> int:
        return TranslationPlaceholders.__format_specifier_pattern.sub("", text).count("%")
