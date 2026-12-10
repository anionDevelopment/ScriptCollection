import re
from ..GeneralUtilities import GeneralUtilities
from .MarkdownLine import MarkdownLine


class MarkdownQuoteFormatter:
    """Ensures that exactly one space follows the quote-marker(s) at the begin of a line.
    Whitespace which has a meaning is kept: The indentation of lists inside of a quote (it is only moved as a whole, so
    the nesting stays the same) and the indentation of indented code-blocks. Lines which are code are not changed."""

    quote_markers_pattern = r"[ \t]*>(?:[ \t]{0,4}>)*"
    __quote_line_pattern = re.compile(r"^(?P<markers>" + quote_markers_pattern + r")(?P<whitespace>[ \t]*)(?P<text>.*)$")
    __list_item_pattern = re.compile(r"^(?:[-+*]|\d{1,9}[.)])(?:[ \t]|$)")

    __depth: int  # amount of quote-markers of the current quote, 0 outside of a quote
    __list_indentation: int  # indentation of the outermost list-item of the current list, None outside of a list
    __is_after_paragraph: bool  # an indented code-block can not interrupt a paragraph
    __is_in_indented_code: bool

    def __init__(self):
        self.__reset(0)

    @GeneralUtilities.check_arguments
    def format(self, lines: list[MarkdownLine]) -> None:
        for line in lines:
            quote_line = self.__quote_line_pattern.match(line.text)
            # Outside of a list a line which is indented by 4 or more characters belongs to an indented code-block.
            if quote_line is None or (not line.is_in_list and len(line.text[:line.text.index(">")].expandtabs(4)) >= 4):
                self.__reset(0)
                continue
            markers = quote_line.group("markers")
            if markers.count(">") != self.__depth:
                self.__reset(markers.count(">"))
            if line.is_code:
                self.__is_after_paragraph = False
            elif quote_line.group("text") == "":
                line.text = markers
                self.__is_after_paragraph = False
            else:
                whitespace = self.__get_whitespace(quote_line.group("whitespace"), quote_line.group("text"))
                line.text = markers + whitespace + quote_line.group("text")

    @GeneralUtilities.check_arguments
    def __reset(self, depth: int) -> None:
        self.__depth = depth
        self.__list_indentation = None
        self.__is_after_paragraph = False
        self.__is_in_indented_code = False

    @GeneralUtilities.check_arguments
    def __get_whitespace(self, whitespace: str, text: str) -> str:
        """Returns the whitespace which has to be between the quote-markers and the text of the line."""
        indentation = len(whitespace.expandtabs(4))
        is_list_item = self.__list_item_pattern.match(text) is not None
        # A list ends with a not indented line after an empty line.
        if self.__list_indentation is not None and not is_list_item and not self.__is_after_paragraph and indentation <= self.__list_indentation:
            self.__list_indentation = None
        # One space belongs to the quote-marker, further 4 spaces make an indented code-block.
        self.__is_in_indented_code = self.__list_indentation is None and indentation >= 5 and (self.__is_in_indented_code or not self.__is_after_paragraph)
        self.__is_after_paragraph = not self.__is_in_indented_code
        if self.__is_in_indented_code:
            return whitespace
        if self.__list_indentation is None:
            if not is_list_item:
                return " "
            self.__list_indentation = max(indentation, 1)
        return " " * max(indentation - (self.__list_indentation - 1), 1)
