# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read report.md back into blocks of words, for the PDF.

It takes the forms that report_text.py writes and nothing else. People can edit a report
before it is merged, and a form that this reader does not know could look different in the
PDF than it does on GitHub. So such a form is an error with the number of its line.
No message repeats a word of the report.
"""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from . import OpenEvalError
from .report_text import BARE_PIPE, FILE_NAME, OTHER_BLOCK

# A word that is longer is cut into boxes, between which a line can break.
_LONGEST_WORD = 24
_BOX = 8

_HEADING = re.compile(r"(#{1,3}) (.+)")
_CLOSED_HEADING = re.compile(r" #+$")
_FIGURE = re.compile(rf"!\[([^\[\]\\]+)\]\(({FILE_NAME.pattern})\)")
_DEFINITION = re.compile(r"\[[^\]]*\]:")
# What would start a block inside an item of a list. A number with a sign is no such thing.
_BLOCK_IN_ITEM = re.compile(
    r"(?:#{1,6}|[-+*]|[0-9]{1,9}[.)])(?: |$)|>|\||-{2,}$|\[[ xX]\] |\[[^\]]*\]:"
)
_TOKEN = re.compile(
    r"\\(?P<escaped>[!-/:-@\[-`{-~])"
    r"|(?<!`)`(?P<code>[^`]+)`(?!`)"
    r"|(?P<bold>\*\*)"
    r"|(?P<under>_+)"
    r"|(?P<markup><[A-Za-z/!?]|&(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);|\]\(|!\[)"
    r"|(?P<text>[^\\`*_~$])"
    r"|(?P<other>.)"
)


class ReportFormError(OpenEvalError):
    """A line of a report has a form that no report has."""

    exit_code = 1

    def __init__(self, line: int, why: str) -> None:
        super().__init__(f"report.md, line {line}: {why}")


@dataclass(frozen=True)
class Piece:
    """A part of a word in one style. A boxed one never breaks, but a line can end after it."""

    text: str
    bold: bool = False
    code: bool = False
    boxed: bool = False


type Word = tuple[Piece, ...]
type Words = tuple[Word, ...]


@dataclass(frozen=True)
class Heading:
    level: int
    words: Words


@dataclass(frozen=True)
class Paragraph:
    words: Words


@dataclass(frozen=True)
class Bullets:
    items: tuple[Words, ...]


@dataclass(frozen=True)
class Table:
    """The first row is the header."""

    rows: tuple[tuple[Words, ...], ...]


@dataclass(frozen=True)
class Figure:
    """An image on its own line. Its words are its alternative text."""

    file: str
    words: Words


type Block = Heading | Paragraph | Bullets | Table | Figure


def plain(words: Words) -> str:
    """The words as a reader sees them, without a style."""
    return " ".join("".join(piece.text for piece in word) for word in words)


def read_blocks(markdown: str) -> tuple[Block, ...]:
    """The blocks of a report. Raises ReportFormError for the first line it cannot take."""
    lines = markdown.split("\n")
    for number, line in enumerate(lines, start=1):
        if not line.isprintable():
            raise ReportFormError(number, "it holds a character that is not printable")
        if line != line.strip():
            raise ReportFormError(number, "it starts or ends with a space")
    blocks = []
    level = 0
    for first, group in _groups(lines):
        block = _read_block(first, group)
        if isinstance(block, Heading):
            if blocks and block.level > level + 1:
                raise ReportFormError(first, "a heading skips a level")
            level = block.level
        blocks.append(block)
    if not blocks or not isinstance(blocks[0], Heading) or blocks[0].level != 1:
        raise ReportFormError(1, "a report starts with its title, as in # Title")
    return tuple(blocks)


def _groups(lines: Sequence[str]) -> Iterator[tuple[int, list[str]]]:
    """The lines between blank ones, with the number of the first."""
    group: list[str] = []
    for number, line in enumerate([*lines, ""], start=1):
        if line:
            group.append(line)
        elif group:
            yield number - len(group), group
            group = []


def _read_block(first: int, lines: Sequence[str]) -> Block:
    start = lines[0]
    if start.startswith("- "):
        return Bullets(tuple(_read_item(at, line) for at, line in enumerate(lines, start=first)))
    if start.startswith("|"):
        return _read_table(first, lines)
    block = _read_line_block(first, start)
    if len(lines) > 1:
        raise ReportFormError(first + 1, "a blank line is missing before it")
    return block


def _read_line_block(number: int, line: str) -> Block:
    """A block that has one line."""
    if found := _HEADING.fullmatch(line):
        if _CLOSED_HEADING.search(line):
            raise ReportFormError(number, "a heading ends with a # that would not be shown")
        return Heading(len(found[1]), _read_words(number, found[2]))
    if found := _FIGURE.fullmatch(line):
        if not found[2].endswith(".svg"):
            raise ReportFormError(number, "a figure must be an .svg, whose text can be checked")
        return Figure(found[2], _read_words(number, found[1]))
    if (OTHER_BLOCK.match(line) and not line.startswith("**")) or _DEFINITION.match(line):
        raise ReportFormError(number, "it starts like a block that a report does not have")
    return Paragraph(_read_words(number, line))


def _read_item(number: int, line: str) -> Words:
    if not line.startswith("- "):
        raise ReportFormError(number, "each line of a list starts with - and a space")
    item = line[2:]
    if item.startswith(" "):
        raise ReportFormError(number, "an item of a list has more than one space after its -")
    if _BLOCK_IN_ITEM.match(item):
        raise ReportFormError(number, "an item of a list starts like another block")
    return _read_words(number, item)


def _read_table(first: int, lines: Sequence[str]) -> Table:
    rows = [_cells(number, line) for number, line in enumerate(lines, start=first)]
    if len(rows) < 2 or any(cell != "---" for cell in rows[1]):
        raise ReportFormError(first + len(rows[:2]) - 1, "a table needs --- below each header")
    for number, row in enumerate(rows, start=first):
        if len(row) != len(rows[0]):
            raise ReportFormError(number, "the row has another number of cells than the header")
    if len(rows) < 3:
        raise ReportFormError(first, "a table needs a row")
    return Table(
        tuple(
            tuple(_read_words(number, cell) for cell in row)
            for number, row in enumerate(rows, start=first)
            if number != first + 1
        )
    )


def _cells(number: int, line: str) -> list[str]:
    """The cells of a row. As on GitHub, an escaped pipe is a pipe before all else is read."""
    # Each match ends with its pipe, and it can start with backslashes that belong to a cell.
    ends = [found.end() for found in BARE_PIPE.finditer(line)]
    if len(ends) < 2 or ends[0] != 1 or ends[-1] != len(line):
        raise ReportFormError(number, "a row of a table starts and ends with a |")
    cells = [line[start : end - 1] for start, end in zip(ends, ends[1:], strict=False)]
    if any(len(cell) < 3 or cell[0] != " " or cell[-1] != " " for cell in cells):
        raise ReportFormError(number, "a cell needs a text with a space on both sides")
    if any(cell[1:-1] != cell.strip() for cell in cells):
        raise ReportFormError(number, "a cell has more than one space beside its text")
    return [cell[1:-1].replace("\\|", "|") for cell in cells]


def _read_words(number: int, line: str) -> Words:
    """The words of a line, once its marks are read."""
    words: list[list[Piece]] = [[]]
    for text, bold, code in _spans(number, line):
        for place, part in enumerate(text.split(" ")):
            if place:
                words.append([])
            word = words[-1]
            if not part:
                continue
            if word and (word[-1].bold, word[-1].code) == (bold, code):
                word[-1] = replace(word[-1], text=word[-1].text + part)
            else:
                word.append(Piece(part, bold, code))
    if not any(words):
        raise ReportFormError(number, "it has a text without a word")
    return tuple(_boxed(word) for word in words if word)


def _spans(number: int, line: str) -> Iterator[tuple[str, bool, bool]]:
    """Each text of a line without its marks, and whether it is bold and code."""
    bold = False
    for found in _TOKEN.finditer(line):
        before, after = line[: found.start()][-1:], line[found.end() :][:1]
        match found.lastgroup:
            case "bold":
                # A mark that touches no word on its inner side is not bold on GitHub.
                opens, closes = _touches(before, after), _touches(after, before)
                if after == "*" or not (closes if bold else opens):
                    raise ReportFormError(number, "it has a ** that does not make a text bold")
                bold = not bold
            case "under" if not (before.isalnum() and after.isalnum()):
                raise ReportFormError(number, "it has a _ that needs a backslash")
            case "markup":
                raise ReportFormError(
                    number, "it has a link, a tag, an image or an entity, or needs a backslash"
                )
            case "other":
                raise ReportFormError(number, "it has a mark that needs a backslash, or a pair")
            case "code":
                yield found["code"], bold, True
            case "escaped":
                yield found["escaped"], bold, False
            case _:
                yield found[0], bold, False
    if bold:
        raise ReportFormError(number, "it has a ** without its pair")


def _touches(outside: str, inside: str) -> bool:
    """Whether a bold mark between these characters belongs to the text inside."""
    if not inside or inside == " ":
        return False
    return inside.isalnum() or not outside or not outside.isalnum()


def _boxed(word: Sequence[Piece]) -> Word:
    if sum(len(piece.text) for piece in word) <= _LONGEST_WORD:
        return tuple(word)
    return tuple(
        replace(piece, text=text, boxed=True) for piece in word for text in _cut(piece.text)
    )


def _cut(text: str) -> Iterator[str]:
    """The text in boxes of 8 characters, or more when a mark belongs to the last one."""
    while text:
        end = _BOX
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        yield text[:end]
        text = text[end:]
