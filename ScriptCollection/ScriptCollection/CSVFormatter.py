import re
from .GeneralUtilities import GeneralUtilities


class CSVFormatter:
    """Formats csv-content by giving all cells of a column the same width, so the content is also readable as plain text."""

    __quote = '"'
    __comment_marker = "#"
    __byte_order_mark = "\ufeff"

    __delimiter: str
    __ignore_comments: bool
    __cell_pattern: re.Pattern

    @GeneralUtilities.check_arguments
    def __init__(self, delimiter: str, ignore_comments: bool):
        """When 'ignore_comments' is set, lines which start with "#" are neither changed nor considered for the widths."""
        GeneralUtilities.assert_condition(len(delimiter) == 1 and delimiter not in (self.__quote, " ", "\r", "\n"), "The delimiter must be exactly one character and must not be a quote, a space or a line-break.")
        self.__delimiter = delimiter
        self.__ignore_comments = ignore_comments
        escaped_delimiter = re.escape(delimiter)
        # The possessive quantifier ensures that a doubled (escaped) quote is never treated as closing quote.
        self.__cell_pattern = re.compile(rf'(?P<quoted>[^\S{escaped_delimiter}]*"(?:[^"]|"")*+"[^{escaped_delimiter}]*)|[^{escaped_delimiter}]*')

    @GeneralUtilities.check_arguments
    def format(self, content: str) -> str:
        """Returns the formatted content:
        - Whitespace around the cells is removed and all cells of a column are filled up with spaces to the same width.
          The last cell of a line is not filled up, so no line gets whitespace at its end.
        - A delimiter inside of a quoted cell does not separate cells, and the content between the quotes is not changed.
        - Empty lines and (if desired) comments are not changed.
        - The line-endings are normalized to LF and a byte-order-mark at the begin is removed.
        Quoted cells which span several lines are not supported and cause a ValueError."""
        lines = content.removeprefix(self.__byte_order_mark).replace("\r\n", "\n").replace("\r", "\n").split("\n")
        rows: dict[int, list[str]] = {index: self.__get_cells(line, index+1) for index, line in enumerate(lines) if self.__is_row(line)}
        widths = self.__get_widths(list(rows.values()))
        for index, cells in rows.items():
            filled_cells = [cell.ljust(widths[column]) for column, cell in enumerate(cells[:-1])]
            lines[index] = self.__delimiter.join(filled_cells+[cells[-1]])
        return "\n".join(lines)

    @GeneralUtilities.check_arguments
    def __is_row(self, line: str) -> bool:
        # Whitespace in front of the comment-marker is accepted as GeneralUtilities.read_csv_file does.
        stripped_line = line.strip()
        is_comment = self.__ignore_comments and stripped_line.startswith(self.__comment_marker)
        return stripped_line != "" and not is_comment

    @GeneralUtilities.check_arguments
    def __get_cells(self, line: str, line_number: int) -> list[str]:
        cells: list[str] = []
        position = 0
        while position <= len(line):
            match = self.__cell_pattern.match(line, position)
            cell = match.group().strip()
            if cell.startswith(self.__quote) and match.group("quoted") is None:
                raise ValueError(f"Line {line_number}: The quoted cell is not closed in the same line.")
            cells.append(cell)
            position = match.end()+1  # skip the delimiter
        return cells

    @GeneralUtilities.check_arguments
    def __get_widths(self, rows: list[list[str]]) -> list[int]:
        amount_of_columns = max((len(row) for row in rows), default=0)
        return [max(len(row[column]) for row in rows if column < len(row)) for column in range(amount_of_columns)]
