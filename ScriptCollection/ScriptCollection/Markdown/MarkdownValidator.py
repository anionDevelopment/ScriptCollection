from ..GeneralUtilities import GeneralUtilities
from .MarkdownLine import MarkdownLine


class MarkdownValidator:
    """Finds problems in a markdown-content which can not be fixed automatically."""

    @GeneralUtilities.check_arguments
    def get_warnings(self, lines: list[MarkdownLine]) -> list[str]:
        """Returns one message for every empty quote and for every fenced code-block without a language. The line-numbers
        in the messages refer to the given lines."""
        warnings: list[tuple[int, str]] = []
        quote_start: int = None  # line-number of the first line of the current quote, None outside of a quote
        quote_has_content = False
        for line_number, line in enumerate(lines, 1):
            if line.info_string_start is not None and line.text[line.info_string_start:] == "":
                warnings.append((line_number, "The code-block has no programming-language."))
            if self.__is_quote(line):
                if quote_start is None:
                    quote_start = line_number
                    quote_has_content = False
                quote_has_content = quote_has_content or line.text.strip(" \t>") != ""
            else:
                if quote_start is not None and not quote_has_content:
                    warnings.append((quote_start, "The quote is empty."))
                quote_start = None
        if quote_start is not None and not quote_has_content:
            warnings.append((quote_start, "The quote is empty."))
        return [f"Line {line_number}: {message}" for line_number, message in sorted(warnings)]

    @GeneralUtilities.check_arguments
    def __is_quote(self, line: MarkdownLine) -> bool:
        if line.quote_depth == 0:
            return False
        # Outside of a list a line which is indented by 4 or more characters belongs to an indented code-block.
        return line.is_in_list or len(line.text[:line.text.index(">")].expandtabs(4)) < 4
