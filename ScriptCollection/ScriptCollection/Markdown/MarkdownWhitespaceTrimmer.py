import re
from ..GeneralUtilities import GeneralUtilities
from .MarkdownLine import MarkdownLine


class MarkdownWhitespaceTrimmer:
    """Removes the whitespace at the begin and at the end of the lines of the continuous text. Code and quotes are not
    changed, and the indentation of list-items and of the content of lists is kept because it defines the nesting."""

    __indented_code_pattern = re.compile(r"^(?: {4}| {0,3}\t)")
    __heading_pattern = re.compile(r"^ {0,3}#{1,6}(\s|$)")
    __list_item_pattern = re.compile(r"^[ \t]*(?:[-+*]|\d{1,9}[.)])(?:[ \t]|$)")

    @GeneralUtilities.check_arguments
    def format(self, lines: list[MarkdownLine]) -> None:
        self.__mark_indented_code_blocks(lines)
        for line in lines:
            if line.is_code or line.text.lstrip().startswith(">"):
                continue
            if not line.ends_in_code:
                line.text = line.text.rstrip(" \t")
            keeps_indentation = self.__list_item_pattern.match(line.text) is not None or (line.is_in_list and line.text.startswith((" ", "\t")))
            if not keeps_indentation:
                line.text = line.text.lstrip(" \t")

    @GeneralUtilities.check_arguments
    def __mark_indented_code_blocks(self, lines: list[MarkdownLine]) -> None:
        """Marks the lines of code-blocks which are defined by an indentation of 4 characters (outside of lists) as code."""
        is_in_code_block = False
        can_start_code_block = True  # an indented code-block can not interrupt a paragraph
        empty_lines: list[MarkdownLine] = []  # empty lines since the last not empty line
        for line in lines:
            if not line.is_code and line.text.strip() == "":
                empty_lines.append(line)
                can_start_code_block = True
                continue
            is_indented = not line.is_code and not line.is_in_list and self.__indented_code_pattern.match(line.text) is not None
            if is_indented and (is_in_code_block or can_start_code_block):
                if is_in_code_block:
                    for empty_line in empty_lines:
                        empty_line.is_code = True
                line.is_code = True
                is_in_code_block = True
            else:
                is_in_code_block = False
                can_start_code_block = line.is_code or self.__heading_pattern.match(line.text) is not None
            empty_lines = []
