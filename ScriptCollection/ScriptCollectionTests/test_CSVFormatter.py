import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from ..ScriptCollection.CSVFormatter import CSVFormatter
from ..ScriptCollection.Executables import FormatCSVFile
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore


class CSVFormatterTests(unittest.TestCase):

    def test_format_aligns_columns_and_ignores_comments_and_empty_lines(self) -> None:
        content = "Name;Value;Note\n# a very long comment;b  \n\nabcdef ; 1;x\ng;;long note\n"
        expected = "Name  ;Value;Note\n# a very long comment;b  \n\nabcdef;1    ;x\ng     ;     ;long note\n"
        formatter = CSVFormatter(";", True)
        result = formatter.format(content)
        self.assertEqual(expected, result)
        self.assertEqual(expected, formatter.format(result))

    def test_format_treats_comments_as_rows_when_desired(self) -> None:
        self.assertEqual("#abc;d\ne   ;f", CSVFormatter(";", False).format("#abc;d\ne;f"))

    def test_format_supports_rows_with_different_amounts_of_cells(self) -> None:
        self.assertEqual("a  ;b;\nccc\nd  ;e", CSVFormatter(";", True).format("a;b;\nccc\nd;e"))

    def test_format_keeps_content_of_quoted_cells(self) -> None:
        self.assertEqual('" a;""b"" ";c\nd          ;5" e', CSVFormatter(";", True).format('" a;""b"" " ; c\nd;5" e'))

    def test_format_supports_other_delimiters(self) -> None:
        for delimiter in [",", "\t", "|", "^", "]", "\\"]:
            with self.subTest(delimiter=delimiter):
                content = f"a{delimiter}{delimiter}b;c\nddd{delimiter}\"e\"{delimiter}f"
                self.assertEqual(f"a  {delimiter}   {delimiter}b;c\nddd{delimiter}\"e\"{delimiter}f", CSVFormatter(delimiter, True).format(content))

    def test_format_fails_if_quoted_cell_is_not_closed_in_the_same_line(self) -> None:
        for cell in ['"b', '"b""']:
            with self.subTest(cell=cell):
                with self.assertRaisesRegex(ValueError, "Line 2"):
                    CSVFormatter(";", True).format(f'a;b\na;{cell}\nc";d')

    def test_constructor_rejects_invalid_delimiters(self) -> None:
        for delimiter in ["", ";;", '"', " ", "\n"]:
            with self.subTest(delimiter=delimiter):
                with self.assertRaises(ValueError):
                    CSVFormatter(delimiter, True)

    def test_format_handles_empty_content(self) -> None:
        self.assertEqual("", CSVFormatter(";", True).format(""))

    def test_format_csv_file_does_not_change_file_which_is_not_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = os.path.join(folder, "Test.csv")
            content = "ä;b\nccc;d\n".encode("latin-1")
            GeneralUtilities.write_binary_to_file(file, content)
            with self.assertRaises(UnicodeDecodeError):
                ScriptCollectionCore().format_csv_file(file, ";", True)
            self.assertEqual(content, GeneralUtilities.read_binary_from_file(file))

    def test_scformatcsvfile_uses_semicolon_and_ignores_comments_by_default(self) -> None:
        for arguments, expected in [([], b"# x;y\na  ;b,c\nddd;e\n"), (["-d", ","], b"# x;y\na;b  ,c\nddd;e\n"), (["-c"], b"# x;y\na  ;b,c\nddd;e\n")]:
            with self.subTest(arguments=arguments), tempfile.TemporaryDirectory() as folder:
                file = os.path.join(folder, "Test.csv")
                GeneralUtilities.write_binary_to_file(file, b"\xef\xbb\xbf# x;y\r\na;b,c\r\nddd;e\r\n")
                with patch.object(sys, "argv", ["scformatcsvfile", "-f", file]+arguments), patch.object(GeneralUtilities, "reconfigure_standard_input_and_outputs"):
                    self.assertEqual(0, FormatCSVFile())
                self.assertEqual(expected, GeneralUtilities.read_binary_from_file(file))
