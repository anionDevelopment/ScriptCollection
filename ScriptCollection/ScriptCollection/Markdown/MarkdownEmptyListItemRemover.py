import re
from ..GeneralUtilities import GeneralUtilities
from .MarkdownLine import MarkdownLine
from .MarkdownQuoteFormatter import MarkdownQuoteFormatter


class MarkdownEmptyListItemRemover:
    """Removes list-items which consist only of their marker ("-", "*", "+", "1." or "1)"), also inside of quotes.
    A list-item whose content starts in the next line is not empty. A line which only looks like an empty list-item is
    kept: It underlines a heading ("-") or is the end of a sentence (like "2026.") if it directly follows a paragraph."""

    __quote_prefix_pattern = re.compile(r"^(?:" + MarkdownQuoteFormatter.quote_markers_pattern + r")?")
    __empty_list_item_pattern = re.compile(r"^(?P<indentation>[ \t]*)(?P<marker>[-+*]|\d{1,9}[.)])[ \t]*$")
    __list_item_pattern = re.compile(r"^[ \t]*(?:[-+*]|\d{1,9}[.)])(?:[ \t]|$)")
    __heading_pattern = re.compile(r"^[ \t]*#{1,6}(\s|$)")

    @GeneralUtilities.check_arguments
    def format(self, lines: list[MarkdownLine]) -> list[MarkdownLine]:
        result: list[MarkdownLine] = []
        for index, line in enumerate(lines):
            next_line = lines[index+1] if index+1 < len(lines) else None
            previous_line = result[-1] if len(result) > 0 else None
            if not self.__is_empty_list_item(previous_line, line, next_line):
                result.append(line)
        return result

    @GeneralUtilities.check_arguments
    def __is_empty_list_item(self, previous_line: MarkdownLine, line: MarkdownLine, next_line: MarkdownLine) -> bool:
        if line.is_code:
            return False
        match = self.__empty_list_item_pattern.match(self.__get_text_without_quote_markers(line))
        if match is None:
            return False
        indentation = len(match.group("indentation").expandtabs(4))
        if next_line is not None and next_line.quote_depth == line.quote_depth:
            next_text = self.__get_text_without_quote_markers(next_line)
            if next_text.strip() != "" and self.__get_indentation(next_text) > indentation+len(match.group("marker")):
                return False  # the content of the list-item starts in the next line
        return not self.__follows_paragraph(previous_line, line, indentation)

    @GeneralUtilities.check_arguments
    def __follows_paragraph(self, previous_line: MarkdownLine, line: MarkdownLine, indentation: int) -> bool:
        if previous_line is None or previous_line.quote_depth < line.quote_depth:
            return False
        previous_text = self.__get_text_without_quote_markers(previous_line)
        if self.__list_item_pattern.match(previous_text) is not None:
            return False
        # In a quote one space belongs to the quote-marker, further 4 spaces make an indented code-block.
        if line.quote_depth > 0 and indentation >= 5:
            return True
        is_end_of_block = previous_line.is_code or previous_text.strip() == "" or self.__heading_pattern.match(previous_text) is not None
        # A deeper indented previous line is the content of a list-item, so the marker starts the next list-item.
        return not is_end_of_block and self.__get_indentation(previous_text) <= indentation

    @GeneralUtilities.check_arguments
    def __get_text_without_quote_markers(self, line: MarkdownLine) -> str:
        if line.quote_depth == 0:
            return line.text
        return line.text[len(self.__quote_prefix_pattern.match(line.text).group()):]

    @GeneralUtilities.check_arguments
    def __get_indentation(self, text: str) -> int:
        return len(text[:len(text)-len(text.lstrip(" \t"))].expandtabs(4))
