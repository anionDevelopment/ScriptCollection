from ..GeneralUtilities import GeneralUtilities
from .MarkdownLine import MarkdownLine


class MarkdownCodeFenceFormatter:
    """Removes all whitespace and not printable characters from the info-string of the opening fence of a fenced
    code-block, so "``` sh " becomes "```sh". The indentation, quote-markers and list-markers in front of the fence are
    kept. The content of the info-string is not validated."""

    @GeneralUtilities.check_arguments
    def format(self, lines: list[MarkdownLine]) -> None:
        for line in lines:
            if line.info_string_start is None:
                continue
            if self.__is_part_of_indented_code_block(line):
                line.info_string_start = None  # such a line is code and not a fence
                continue
            fence_character = line.text[line.info_string_start-1]
            info_string = "".join(character for character in line.text[line.info_string_start:] if character.isprintable() and not character.isspace())
            # "~~~ ~a" would otherwise become a longer fence which is not closed by the existing closing fence anymore.
            if not info_string.startswith(fence_character):
                line.text = line.text[:line.info_string_start] + info_string

    @GeneralUtilities.check_arguments
    def __is_part_of_indented_code_block(self, line: MarkdownLine) -> bool:
        if line.is_in_list:
            return False
        text = line.text
        for _ in range(line.quote_depth):
            text = text[text.index(">")+1:]
        # In a quote one space belongs to the quote-marker.
        maximal_indentation_of_a_fence = 3 if line.quote_depth == 0 else 4
        return len(text[:len(text)-len(text.lstrip(" \t"))].expandtabs(4)) > maximal_indentation_of_a_fence
