import re
from ..GeneralUtilities import GeneralUtilities
from .MarkdownQuoteFormatter import MarkdownQuoteFormatter


class MarkdownCommentDetector:
    """Finds HTML-comments ("<!-- ... -->"). A "<!--" which is escaped or part of inline-code does not start a comment."""

    __token_pattern = re.compile(r"(?<![`\\])(`+)(?!`).*?(?<!`)\1(?!`)|\\.|(?P<opening><!--)")
    __prefix_of_comment_block_pattern = re.compile(r"^(?:" + MarkdownQuoteFormatter.quote_markers_pattern + r")?[ \t]{0,3}$")
    __line_which_starts_with_comment_pattern = re.compile(r"^(?:" + MarkdownQuoteFormatter.quote_markers_pattern + r")?[ \t]*<!--")

    @GeneralUtilities.check_arguments
    def starts_with_comment(self, line: str) -> bool:
        return self.__line_which_starts_with_comment_pattern.match(line) is not None

    @GeneralUtilities.check_arguments
    def is_comment_open_at_end(self, line: str, is_open_at_begin: bool, is_closed_later: bool) -> bool:
        """Decides whether a comment is continued in the next line. 'is_closed_later' states whether one of the following
        lines contains "-->". A comment which is never closed only counts if the line begins with it, because it then
        reaches until the end of the content. Everywhere else such a "<!--" is just text."""
        position = 0
        if is_open_at_begin:
            end = line.find("-->")
            if end == -1:
                return True
            position = end+3
        while (token := self.__token_pattern.search(line, position)) is not None:
            position = token.end()
            if token.group("opening") is None:
                continue
            end = line.find("-->", token.start()+2)  # "<!-->" is a complete comment
            if end == -1:
                return is_closed_later or self.__prefix_of_comment_block_pattern.match(line[:token.start()]) is not None
            position = end+3
        return False
