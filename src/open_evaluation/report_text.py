# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown of a report: the few forms that the PDF writer also reads.

Those are headings of three levels, paragraphs, lists with "- ", pipe tables, images
on a line of their own, and bold and code inside a line. Text from outside goes
through escape_outside. Every other text is ours, and a form that it would break is
an error of ours, so it raises ValueError.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence

_MARKUP = re.compile(r"[\\`*_\[\]<>#!|~&${}]")
_LINE_START = re.compile(r"(\d*)([-+=.)])")
_WWW = re.compile(r"(www)\. ?", re.IGNORECASE)
_OTHER_BLOCK = re.compile(r"#|[-+*>|=] ?|!\[|\d+[.)]")
_BARE_PIPE = re.compile(r"(?<!\\)(?:\\\\)*\|")
_FILE_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]*")


def heading(level: int, text: str) -> str:
    if not 1 <= level <= 3:
        raise ValueError("a report has headings of level 1 to 3")
    return f"{'#' * level} {_one_line(text)}"


def paragraph(*sentences: str) -> str:
    text = _one_line(" ".join(sentences))
    # Bold is the one mark that a paragraph can start with.
    if _OTHER_BLOCK.match(text) and not text.startswith("**"):
        raise ValueError("a paragraph starts like another block")
    return text


def bullets(items: Iterable[str]) -> str:
    lines = [f"- {_one_line(item)}" for item in items]
    if not lines:
        raise ValueError("a list needs an item")
    return "\n".join(lines)


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    cells = [header, ["---"] * len(header), *rows]
    if len(cells) < 3:
        raise ValueError("a table needs a row")
    if any(len(row) != len(header) for row in cells):
        raise ValueError("a row of a table has another number of cells than its header")
    if any(_BARE_PIPE.search(cell) for row in cells for cell in row):
        raise ValueError("a cell holds a pipe that is not escaped")
    return "\n".join(f"| {' | '.join(map(_one_line, row))} |" for row in cells)


def image(alt: str, file_name: str) -> str:
    if re.search(r"[\[\]\\]", alt) or not _FILE_NAME.fullmatch(file_name):
        raise ValueError("an image needs a plain text and a plain file name")
    return f"![{_one_line(alt)}]({file_name})"


def code(text: str) -> str:
    if "`" in text or not text:
        raise ValueError("code cannot be empty or hold a backtick")
    return f"`{_one_line(text)}`"


def bold(text: str) -> str:
    return f"**{_one_line(text)}**"


def document(blocks: Iterable[str]) -> str:
    return "\n\n".join(blocks) + "\n"


def escape_outside(text: str) -> str:
    """Text that someone else wrote, as one line that is only text.

    A backslash turns off every mark. That is not enough for an address, because
    some readers look for links and names after the backslashes are gone. So
    an address is broken with a space, and @ is written as (at).
    """
    # An invisible character is left out, and any other that cannot be shown is a space.
    seen = "".join(
        char if char.isprintable() else " " for char in text if unicodedata.category(char) != "Cf"
    )
    line = " ".join(seen.split())
    if not line:
        return "(no readable text)"
    line = line.replace("://", ": //").replace("@", "(at)")
    line = _MARKUP.sub(r"\\\g<0>", line)
    # A space alone is not enough here: "www. example.org" can still become a link.
    line = _WWW.sub(r"\1\\. ", line).rstrip()
    # A list, a rule or an underline is one only at the start.
    return _LINE_START.sub(r"\1\\\2", line, count=1) if _LINE_START.match(line) else line


def _one_line(text: str) -> str:
    if len(text.splitlines()) > 1 or text != text.strip() or not text:
        raise ValueError("a text in a report must be one line, and not empty")
    return text
