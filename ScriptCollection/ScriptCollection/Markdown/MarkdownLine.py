from ..GeneralUtilities import GeneralUtilities


class MarkdownLine:
    """A line of a markdown-content together with the information which is required to format it."""

    text: str
    is_code: bool  # whether the line is (a part of) a code-snippet or a comment; code is never changed by any formatting-rule
    is_in_list: bool  # whether a list is open in front of the line
    ends_in_code: bool  # whether inline-code or a comment of this line is continued in the next line
    is_comment_continuation: bool  # whether the line starts inside of a comment
    quote_depth: int  # amount of quote-markers of the quote which contains the line, 0 outside of a quote
    info_string_start: int  # position behind the fence if the line opens a fenced code-block, otherwise None

    @GeneralUtilities.check_arguments
    def __init__(self, text: str, is_code: bool):
        self.text = text
        self.is_code = is_code
        self.is_in_list = False
        self.ends_in_code = False
        self.is_comment_continuation = False
        self.quote_depth = 0
        self.info_string_start = None
