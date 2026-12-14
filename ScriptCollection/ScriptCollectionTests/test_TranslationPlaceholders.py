import unittest
from ..ScriptCollection.TranslationPlaceholders import TranslationPlaceholders


class TranslationPlaceholdersTests(unittest.TestCase):

    def test_translation_keeps_placeholders_accepts_a_translation_with_the_same_format_specifiers(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("Version %1$s", "Версия %1$s")

    def test_translation_keeps_placeholders_accepts_reordered_positional_format_specifiers(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("%1$s on %2$s", "%2$s の %1$s")

    def test_translation_keeps_placeholders_accepts_a_translation_with_the_same_named_arguments(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("Hello {name}", "Hallo {name}")

    def test_translation_keeps_placeholders_accepts_a_text_without_placeholders(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("Save", "Speichern")

    def test_translation_keeps_placeholders_accepts_a_percent_sign_in_a_text_without_format_specifiers(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("100% done", "100 % erledigt")

    def test_translation_keeps_placeholders_accepts_an_escaped_percent_sign(self) -> None:
        assert TranslationPlaceholders.translation_keeps_placeholders("%1$d%% done", "%1$d%% erledigt")

    def test_translation_keeps_placeholders_rejects_a_truncated_format_specifier(self) -> None:
        assert not TranslationPlaceholders.translation_keeps_placeholders("Version %1$s", "Версия %1$")

    def test_translation_keeps_placeholders_rejects_a_missing_format_specifier(self) -> None:
        assert not TranslationPlaceholders.translation_keeps_placeholders("cannot delete currently checked out branch %s", "לא ניתן למחוק כעת את אחוזי השרשרת")

    def test_translation_keeps_placeholders_rejects_a_format_specifier_with_an_inserted_space(self) -> None:
        assert not TranslationPlaceholders.translation_keeps_placeholders("Choose app to open %s remote", "Choisir une application pour ouvrir % s à distance")

    def test_translation_keeps_placeholders_rejects_a_translated_named_argument(self) -> None:
        assert not TranslationPlaceholders.translation_keeps_placeholders("{pernasToWin} legs to win", "{pernasParaGanhar} pernas para ganhar")

    def test_translation_keeps_placeholders_rejects_a_duplicated_placeholder(self) -> None:
        assert not TranslationPlaceholders.translation_keeps_placeholders("Copied %1$s", "%1$s %1$s")
