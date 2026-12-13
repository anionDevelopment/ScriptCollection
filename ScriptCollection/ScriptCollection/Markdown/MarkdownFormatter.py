import re
from ..GeneralUtilities import GeneralUtilities
from .MarkdownCodeFenceFormatter import MarkdownCodeFenceFormatter
from .MarkdownCommentDetector import MarkdownCommentDetector
from .MarkdownEmptyListItemRemover import MarkdownEmptyListItemRemover
from .MarkdownLine import MarkdownLine
from .MarkdownQuoteFormatter import MarkdownQuoteFormatter
from .MarkdownValidator import MarkdownValidator
from .MarkdownWhitespaceTrimmer import MarkdownWhitespaceTrimmer


class MarkdownFormatter:
    """Formats markdown-content. The only changes which are done to code-snippets concern the fences of fenced
    code-blocks: A closing fence which is written directly behind the last line of the code is moved to its own line and
    whitespace is removed from the line of the opening fence (see MarkdownCodeFenceFormatter)."""

    # A fence can be written directly behind a list-marker ("- ```bash"). The info-string of a backtick-fence must not
    # contain a backtick, because otherwise the line is inline-code like "```a```".
    __opening_fence_pattern = re.compile(r"^(?P<prefix>[ \t]*(?:(?:[-+*]|\d{1,9}[.)])[ \t]+)*)(?P<fence>`{3,}(?=[^`]*$)|~{3,})")
    __quote_prefix_pattern = re.compile(r"^(?:" + MarkdownQuoteFormatter.quote_markers_pattern + r")?")
    __code_span_pattern = re.compile(r"(?<![`\\])(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
    __table_row_token_pattern = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)|<!--.*?-->|\\.|(?P<separator>\|)")
    __list_item_pattern = re.compile(r"^(?P<indentation>[ \t]*)(?P<marker>[-+*]|\d{1,9}[.)])(?P<text>[^ \t].*)$")
    __properly_written_list_item_pattern = re.compile(r"^[ \t]*(?:[-+*]|\d{1,9}[.)])[ \t]")

    __bare_list_marker_pattern = re.compile(r"^[ \t]{0,3}(?:[-+*]|\d{1,9}[.)])$")

    @GeneralUtilities.check_arguments
    def format(self, content: str) -> tuple[str, list[str]]:
        """Returns the formatted content and the warnings about problems which can not be fixed automatically (see
        MarkdownValidator). Formats the given markdown-content:
        - The marker of a list-item ("-", "*", "+", "1." or "1)") gets a space behind it.
        - The quote-marker (">") at the begin of a line is followed by exactly one space (see MarkdownQuoteFormatter).
        - Every heading ("# ...", "## ...", etc.) gets an empty line in front of it (except a heading in the first line).
        - Every table gets the same width for all cells of a column, so the table is also readable as plain text.
        - Whitespace at the begin and at the end of the lines of the continuous text is removed (see
          MarkdownWhitespaceTrimmer).
        - Empty list-items are removed (see MarkdownEmptyListItemRemover).
        - Several consecutive empty lines are reduced to one empty line.
        - The line of the opening fence of a code-block does not contain whitespace behind the fence.
        - The closing fence of a code-block gets its own line.
        - The content ends with exactly one line-break which directly follows the last visible character, so whitespace
          and empty lines at the end are removed, also if they belong to a code-snippet or a comment.
        Apart from the last three rules, code-snippets (fenced code-blocks and inline-code) are not changed, because there the
        content is not markdown. The same applies to a YAML-front-matter, to "<pre>"-blocks and to the content of comments
        ("<!-- ... -->"). A line which begins with a comment is not changed at all.
        The result always uses LF as line-ending, also in code and comments, because this is not considered as
        formatting."""
        normalized_content = content.replace("\r\n", "\n").replace("\r", "\n")
        lines = self.__parse(normalized_content.removesuffix("\n"))
        self.__mark_lines_inside_of_inline_code(lines)
        self.__add_space_behind_list_markers(lines)
        MarkdownWhitespaceTrimmer().format(lines)
        MarkdownQuoteFormatter().format(lines)
        MarkdownCodeFenceFormatter().format(lines)
        # This must happen before the removal of duplicated empty lines because removing a list-item can create them.
        lines = MarkdownEmptyListItemRemover().format(lines)
        lines = self.__ensure_empty_line_before_headings(lines)
        lines = self.__format_tables(lines)
        lines = self.__remove_duplicated_empty_lines(lines)
        result = self.__ensure_exactly_one_line_break_at_end("\n".join(line.text for line in lines))
        return (result, MarkdownValidator().get_warnings(lines))

    @GeneralUtilities.check_arguments
    def __ensure_exactly_one_line_break_at_end(self, content: str) -> str:
        """Returns the content without the whitespace and the empty lines at its end, followed by exactly one line-break.
        Content which consists only of whitespace has no last visible character the line-break could follow, so the
        result is empty then."""
        content_without_trailing_whitespace = content.rstrip()
        if content_without_trailing_whitespace == "":
            return ""
        return content_without_trailing_whitespace + "\n"

    @GeneralUtilities.check_arguments
    def __parse(self, content: str) -> list[MarkdownLine]:
        """Splits the content into lines, marks the lines of fenced code-blocks (including the fences) and of comments as
        code and moves closing fences to their own line. A code-block or comment can be located inside of a quote."""
        result: list[MarkdownLine] = []
        fence: str = None  # fence of the code-block the current line is located in, None outside of a code-block
        closing_fence_prefix: str = None  # quote-markers and indentation of the closing fence
        quote_depth = 0  # amount of quote-markers in front of the code-block
        is_in_pre_block = False
        comment_detector = MarkdownCommentDetector()
        is_in_comment = False
        is_in_comment_block = False  # whether the current comment is the begin of its line
        comment_quote_depth = 0  # amount of quote-markers in front of the current comment
        all_lines = content.split("\n")
        front_matter_length = self.__get_front_matter_length(all_lines)
        result += [MarkdownLine(line, True) for line in all_lines[:front_matter_length]]
        index_of_last_comment_end = max((index for index, line in enumerate(all_lines) if "-->" in line), default=-1)
        for index, line in enumerate(all_lines[front_matter_length:], front_matter_length):
            is_closed_later = index < index_of_last_comment_end
            if is_in_comment:
                quote_depth_of_line = self.__quote_prefix_pattern.match(line).group().count(">")
                if is_in_comment_block and quote_depth_of_line < comment_quote_depth:
                    is_in_comment = False  # the end of a quote also ends the comment-blocks inside of it
                else:
                    comment_line = MarkdownLine(line, True)
                    comment_line.is_comment_continuation = True
                    comment_line.quote_depth = min(quote_depth_of_line, comment_quote_depth)
                    is_in_comment = comment_detector.is_comment_open_at_end(line, True, is_closed_later)
                    comment_line.ends_in_code = is_in_comment
                    result.append(comment_line)
                    continue
            if fence is None and (is_in_pre_block or re.match(r"^[ \t]*<pre[\s>]", line + " ", re.IGNORECASE) is not None):
                result.append(MarkdownLine(line, True))
                is_in_pre_block = "</pre>" not in line.lower()
                continue
            quote_prefix = self.__quote_prefix_pattern.match(line).group()
            if fence is not None and quote_prefix.count(">") < quote_depth:
                fence = None  # the end of a quote also ends the code-blocks inside of it
            if fence is None:
                info_string_start: int = None
                opening_fence = self.__opening_fence_pattern.match(line[len(quote_prefix):])
                if opening_fence is not None:
                    fence = opening_fence.group("fence")
                    quote_depth = quote_prefix.count(">")
                    closing_fence_prefix = quote_prefix + re.sub(r"[^\t]", " ", opening_fence.group("prefix"))
                    info_string_start = len(quote_prefix) + opening_fence.end()
                parsed_line = MarkdownLine(line, opening_fence is not None)
                parsed_line.quote_depth = quote_prefix.count(">")
                parsed_line.info_string_start = info_string_start
                if opening_fence is None:
                    is_in_comment = comment_detector.is_comment_open_at_end(line, False, is_closed_later)
                    is_in_comment_block = comment_detector.starts_with_comment(line)
                    comment_quote_depth = parsed_line.quote_depth
                    parsed_line.is_code = is_in_comment_block
                    parsed_line.ends_in_code = is_in_comment
                result.append(parsed_line)
                continue
            # Further ">" belong to the code.
            quote_prefix = re.match(r"^(?:[ \t]*>){" + str(quote_depth) + "}", line).group()
            code = line[len(quote_prefix):]
            amount_of_previous_lines = len(result)
            if self.__is_closing_fence(code, fence):
                result.append(MarkdownLine(line, True))
                fence = None
            else:
                code_before_fence = self.__get_code_before_appended_closing_fence(code, fence)
                if code_before_fence is None:
                    result.append(MarkdownLine(line, True))
                else:
                    result.append(MarkdownLine(quote_prefix + code_before_fence, True))
                    result.append(MarkdownLine(closing_fence_prefix + fence, True))
                    fence = None
            for code_line in result[amount_of_previous_lines:]:
                code_line.quote_depth = quote_depth
        return result

    @GeneralUtilities.check_arguments
    def __get_front_matter_length(self, lines: list[str]) -> int:
        """Returns the amount of lines of the YAML-front-matter at the begin of the content, 0 if there is none."""
        # A "---" which is followed by an empty line is a horizontal rule.
        if len(lines) < 2 or lines[0].lstrip("\ufeff").rstrip() != "---" or lines[1].strip() == "":
            return 0
        for index in range(1, len(lines)):
            if lines[index].rstrip() in ("---", "..."):
                return index+1
        return 0

    @GeneralUtilities.check_arguments
    def __is_closing_fence(self, line: str, fence: str) -> bool:
        # A closing fence has at least the length of the opening fence, so "```" does not close a "````"-block.
        stripped_line = line.strip()
        return stripped_line.startswith(fence) and stripped_line.strip(fence[0]) == ""

    @GeneralUtilities.check_arguments
    def __get_code_before_appended_closing_fence(self, line: str, fence: str) -> str:
        """Returns the code of a line like "code```" or None if the line does not end with the closing fence."""
        stripped_line = line.rstrip()
        if not stripped_line.endswith(fence):
            return None
        code = stripped_line[:-len(fence)]
        # If the fence also occurs in the code then the backticks belong to the code (for example "a ```b```").
        if code.strip() == "" or code.endswith(fence[0]) or fence in code:
            return None
        return code

    @GeneralUtilities.check_arguments
    def __mark_lines_inside_of_inline_code(self, lines: list[MarkdownLine]) -> None:
        """Marks lines as code which start inside of inline-code which began in a previous line of the same block."""
        block: list[MarkdownLine] = []
        for line in lines:
            stripped_line = line.text.lstrip()
            is_single_line_block = line.is_code or stripped_line.strip("> \t") == "" or stripped_line.startswith("|") or self.__is_heading(line.text)
            if is_single_line_block or self.__properly_written_list_item_pattern.match(line.text) is not None:
                self.__mark_continuation_lines_of_inline_code(block)
                block = []
            if not is_single_line_block:
                block.append(line)
        self.__mark_continuation_lines_of_inline_code(block)

    @GeneralUtilities.check_arguments
    def __mark_continuation_lines_of_inline_code(self, block: list[MarkdownLine]) -> None:
        text = "\n".join(line.text for line in block)
        code_spans = [match.span() for match in self.__code_span_pattern.finditer(text)]
        start_of_line = 0
        for line in block:
            end_of_line = start_of_line+len(line.text)
            if any(start < start_of_line < end for start, end in code_spans):
                line.is_code = True
            line.ends_in_code = line.ends_in_code or any(start < end_of_line < end for start, end in code_spans)
            start_of_line += len(line.text)+1

    @GeneralUtilities.check_arguments
    def __add_space_behind_list_markers(self, lines: list[MarkdownLine]) -> None:
        is_in_list = False
        is_after_empty_line = True  # the begin of the content separates blocks like an empty line
        for line in lines:
            if line.is_comment_continuation:  # the content of a comment does not start or end a list
                line.is_in_list = is_in_list
                continue
            # A line which is indented by less than 2 characters ends a list, except it continues a paragraph of the list.
            if line.text.strip() != "" and not line.text.startswith(("  ", "\t")) and (is_after_empty_line or self.__is_heading(line.text) or line.is_code):
                is_in_list = False
            is_after_block_end = is_after_empty_line
            is_after_empty_line = line.text.strip() == ""
            line.is_in_list = is_in_list
            if line.is_code:
                continue
            list_item = self.__list_item_pattern.match(line.text)
            # Outside of a list a line which is indented by 4 or more characters belongs to an indented code-block.
            if list_item is not None and (is_in_list or len(list_item.group("indentation").expandtabs(4)) < 4) \
                    and self.__is_text_of_list_item(list_item.group("marker"), list_item.group("text")):
                line.text = f"{list_item.group('indentation')}{list_item.group('marker')} {list_item.group('text')}"
            # A marker without text starts a list only at the begin of a block, otherwise it can be something like "2026.".
            if self.__properly_written_list_item_pattern.match(line.text) is not None or (is_after_block_end and self.__bare_list_marker_pattern.match(line.text) is not None):
                is_in_list = True

    @GeneralUtilities.check_arguments
    def __is_text_of_list_item(self, marker: str, text: str) -> bool:
        """Decides whether a line like "-text" is meant to be a list-item or something else which starts with the same
        character, like emphasized text, a horizontal rule or a number."""
        if marker == "*":
            if text[0] in "*.-/_=)>:,;":
                return False
            # A second "*" which closes the first one means that the line starts with emphasized text.
            return re.search(r"(?<![\s\\*])\*(?!\*)", self.__code_span_pattern.sub("code", text)) is None
        if marker in ("-", "+"):
            return text[0] not in "-+=>" and re.match(r"\.?\d", text) is None
        return text[0] not in ".)" and not text[0].isdigit()  # for example "1.5" or "2026.12.10"

    @GeneralUtilities.check_arguments
    def __is_heading(self, text: str) -> bool:
        return re.match(r"^ {0,3}#{1,6}(\s|$)", text) is not None

    @GeneralUtilities.check_arguments
    def __ensure_empty_line_before_headings(self, lines: list[MarkdownLine]) -> list[MarkdownLine]:
        result: list[MarkdownLine] = []
        for line in lines:
            if not line.is_code and self.__is_heading(line.text) and len(result) > 0 and result[-1].text.strip() != "":
                result.append(MarkdownLine("", False))
            result.append(line)
        return result

    @GeneralUtilities.check_arguments
    def __format_tables(self, lines: list[MarkdownLine]) -> list[MarkdownLine]:
        result: list[MarkdownLine] = []
        table_lines: list[str] = []
        for line in lines:
            if not line.is_code and not line.ends_in_code and line.text.lstrip().startswith("|"):
                table_lines.append(line.text)
            else:
                result += [MarkdownLine(text, False) for text in self.__format_table(table_lines)]
                table_lines = []
                result.append(line)
        result += [MarkdownLine(text, False) for text in self.__format_table(table_lines)]
        return result

    @GeneralUtilities.check_arguments
    def __format_table(self, table_lines: list[str]) -> list[str]:
        """Returns the given lines (which all start with "|") with the same width for all cells of a column. Lines which are
        not a table (no separator-row like "| --- | :-: |" as second line) are returned unchanged."""
        separator_cell_pattern = r":?-+:?"
        rows: list[list[str]] = [self.__get_cells_of_table_row(line) for line in table_lines]
        if len(rows) < 2 or not all(re.fullmatch(separator_cell_pattern, cell) is not None for cell in rows[1]):
            return table_lines
        amount_of_columns = max(len(row) for row in rows)
        rows = [row+[""]*(amount_of_columns-len(row)) for row in rows]
        # A separator-cell needs at least 3 characters (for example ":-:").
        widths: list[int] = [max([3]+[len(row[column]) for index, row in enumerate(rows) if index != 1]) for column in range(amount_of_columns)]
        indentation = table_lines[0][:len(table_lines[0])-len(table_lines[0].lstrip())]
        result: list[str] = []
        for index, row in enumerate(rows):
            if index == 1:
                cells = [self.__get_table_separator_cell(cell, widths[column]) for column, cell in enumerate(row)]
            else:
                cells = [cell.ljust(widths[column]) for column, cell in enumerate(row)]
            result.append(f"{indentation}| {' | '.join(cells)} |")
        return result

    @GeneralUtilities.check_arguments
    def __get_cells_of_table_row(self, line: str) -> list[str]:
        # A "|" which is escaped ("\|") or part of inline-code does not separate cells.
        row = line.strip()[1:]
        cells: list[str] = []
        start_of_cell = 0
        for token in self.__table_row_token_pattern.finditer(row):
            if token.group("separator") is not None:
                cells.append(row[start_of_cell:token.start()].strip())
                start_of_cell = token.end()
        last_cell = row[start_of_cell:].strip()
        # A trailing "|" ends the row and does not start a further cell.
        if last_cell != "" or len(cells) == 0:
            cells.append(last_cell)
        return cells

    @GeneralUtilities.check_arguments
    def __get_table_separator_cell(self, separator_cell: str, width: int) -> str:
        # The colons define the alignment of the column and are kept.
        left = ":" if separator_cell.startswith(":") else ""
        right = ":" if separator_cell.endswith(":") else ""
        return left+"-"*(width-len(left)-len(right))+right

    @GeneralUtilities.check_arguments
    def __remove_duplicated_empty_lines(self, lines: list[MarkdownLine]) -> list[MarkdownLine]:
        result: list[MarkdownLine] = []
        for line in lines:
            is_duplicated_empty_line = line.text == "" and not line.is_code and len(result) > 0 and result[-1].text == "" and not result[-1].is_code
            if not is_duplicated_empty_line:
                result.append(line)
        return result
