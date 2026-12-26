# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reader of report.md: what it takes, and that it refuses all the rest by line."""

import pytest

from open_evaluation.cycle_report import REPORT_FILE, render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.report_blocks import (
    Bullets,
    Figure,
    Heading,
    Paragraph,
    Piece,
    ReportFormError,
    Table,
    plain,
    read_blocks,
)
from open_evaluation.report_text import bullets, document, escape_outside, heading, paragraph, table
from report_data import deviation, result_of, with_candidate
from test_report_text import HOSTILE, shown


def one(text: str) -> object:
    """The only block of a report with this text below its title."""
    [_, block] = read_blocks(f"# Title\n\n{text}\n")
    return block


def pieces(text: str) -> list[Piece]:
    """The pieces of a paragraph, whichever words they are in."""
    block = one(text)
    assert isinstance(block, Paragraph)
    return [piece for word in block.words for piece in word]


def test_every_block_of_a_report_is_read() -> None:
    blocks = read_blocks(
        "# A title\n\n## Part\n\n### Small part\n\nSome words.\n\n- one\n- two words\n\n"
        "| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 | 4 |\n\n![A figure](some-figure.svg)\n"
    )
    assert [type(block) for block in blocks] == [
        *(Heading, Heading, Heading, Paragraph, Bullets, Table, Figure)
    ]
    assert [block.level for block in blocks[:3]] == [1, 2, 3]
    assert [plain(block.words) for block in blocks[:4]] == [
        *("A title", "Part", "Small part", "Some words.")
    ]
    assert [plain(item) for item in blocks[4].items] == ["one", "two words"]
    assert [[plain(cell) for cell in row] for row in blocks[5].rows] == [
        *(["A", "B"], ["1", "2"], ["3", "4"])
    ]
    assert (plain(blocks[6].words), blocks[6].file) == ("A figure", "some-figure.svg")


def test_bold_and_code_are_marked_and_their_marks_are_gone() -> None:
    assert pieces("**Not even.** See `a_b*c\\d`, x") == [
        Piece("Not", bold=True),
        Piece("even.", bold=True),
        Piece("See"),
        Piece("a_b*c\\d", code=True),
        Piece(","),
        Piece("x"),
    ]


def test_an_escaped_mark_is_part_of_its_word() -> None:
    assert pieces("k\\_min \\*\\*x\\*\\* \\\\") == [Piece("k_min"), Piece("**x**"), Piece("\\")]


@pytest.mark.parametrize(
    "text", ["k_min", "a < b", "a <3", "x & y", "[0.1, 0.2]", "5 # 6", "a | b"]
)
def test_a_mark_that_does_nothing_can_stand_alone(text: str) -> None:
    assert plain(one(text).words) == text


@pytest.mark.parametrize("text", HOSTILE)
def test_outside_text_comes_back_as_a_reader_sees_it(text: str) -> None:
    escaped = escape_outside(text)
    first, *blocks = read_blocks(
        document(
            [
                heading(1, escaped),
                paragraph(escaped),
                bullets([escaped, escaped]),
                table([escaped, "B"], [["x", escaped]]),
            ]
        )
    )
    [words, items, cells] = blocks
    found = [first.words, words.words, *items.items, cells.rows[0][0], cells.rows[1][1]]
    assert {plain(line) for line in found} == {shown(escaped)}


def test_a_pipe_in_code_in_a_cell_needs_its_backslash() -> None:
    block = one("| A |\n| --- |\n| `a\\|b` \\\\ |")
    assert plain(block.rows[1][0]) == "a|b \\"
    assert block.rows[1][0][0] == (Piece("a|b", code=True),)


def test_a_long_word_is_cut_into_boxed_pieces_that_lose_nothing() -> None:
    digest = "0123456789abcdef" * 4
    [short, long] = one(f"{'x' * 24} (`{digest}`).").words
    assert short == (Piece("x" * 24),)
    assert all(piece.boxed and len(piece.text) <= 8 for piece in long)
    assert "".join(piece.text for piece in long) == f"({digest})."
    assert [piece.code for piece in long] == [False, *[True] * 8, False]


def test_a_long_word_is_not_cut_before_a_combining_mark() -> None:
    [word] = one("e\u0301" * 20).words
    assert not any(piece.text.startswith("\u0301") for piece in word)
    assert "".join(piece.text for piece in word) == "e\u0301" * 20


BAD = {
    "another heading level": "#### Deep",
    "a heading without its space": "#Title",
    "a closed heading": "## Part ##",
    "a heading and text": "## Part\ntext",
    "two lines": "one\ntwo",
    "an underlined heading": "one\n===",
    "a quote": "> one",
    "a numbered list": "1. one",
    "another list mark": "* one",
    "a plus list": "+ one",
    "a rule": "---",
    "another rule": "___",
    "an indented line": "    code",
    "a space at the end": "one ",
    "a line with only a space": "one\n \ntwo",
    "a fence": "```",
    "a tilde fence": "~~~",
    "a list with other text": "- one\ntwo",
    "a list in a list": "- one\n  - two",
    "a list on a list's line": "- - one",
    "a heading in a list": "- # one",
    "a task": "- [ ] one",
    "an empty item": "- one\n-",
    "a definition": "[x]: http",
    "a definition in a list": "- [x]: http",
    "a lone star": "a * b",
    "emphasis": "*a*",
    "a lone bold mark": "**a",
    "a bold mark before a space": "** a**",
    "a bold mark after a space": "**a **",
    "a bold mark that stays a mark": "a**(b)** c",
    "empty bold": "a **** b",
    "a lone backtick": "a ` b",
    "double backticks": "``a``",
    "joined code": "`a``b`",
    "a backslash before a letter": "a\\b",
    "a backslash at the end": "a\\",
    "a tag": "a <b>c",
    "a closing tag": "a </b>",
    "a comment": "<!-- a -->",
    "an address in angle brackets": "<http://x>",
    "crossed out": "~~a~~",
    "crossed out with one": "~a~",
    "underscores for emphasis": "_a_",
    "underscores for bold": "a __b__",
    "mathematics": "$a$",
    "a link": "a [b](c)",
    "an image in a line": "a ![b](c.svg)",
    "an entity": "a &amp; b",
    "a numbered entity": "a &#35; b",
    "a hexadecimal entity": "a &#x23; b",
    "a pixel image": "![a](b.png)",
    "a figure of another folder": "![a](../b.svg)",
    "a figure on the web": "![a](http://b.svg)",
    "a figure without words": "![](b.svg)",
    "a figure and text": "![a](b.svg)\ntext",
    "a tab": "a\tb",
    "a carriage return": "a\rb",
    "a soft hyphen": "a\u00adb",
    "a zero-width space": "a\u200bb",
    "a direction mark": "a\u202eb",
    "a hard space": "a\u00a0b",
    "a line separator": "a\u2028b",
    "a table without rows": "| A |\n| --- |",
    "a table without its line": "| A |\n| b |",
    "a table with columns to the right": "| A |\n| ---: |\n| b |",
    "a table with another number of cells": "| A | B |\n| --- | --- |\n| b |",
    "an open row": "| A |\n| --- |\n| b",
    "an empty cell": "| A | B |\n| --- | --- |\n|  | b |",
    "a pipe in code in a cell": "| A |\n| --- |\n| `a|b` |",
    "a table and text": "| A |\n| --- |\n| b |\ntext",
}
_LINES = {
    "a heading and text": 6,
    "two lines": 6,
    "an underlined heading": 6,
    "a line with only a space": 6,
    "a list with other text": 6,
    "a list in a list": 6,
    "an empty item": 6,
    "a figure and text": 6,
    "a table without its line": 6,
    "a table with columns to the right": 6,
    "a table with another number of cells": 7,
    "an open row": 7,
    "an empty cell": 7,
    "a pipe in code in a cell": 7,
    "a table and text": 8,
}


@pytest.mark.parametrize("name", BAD)
def test_another_form_is_refused_with_its_line(name: str) -> None:
    with pytest.raises(
        ReportFormError, match=rf"^report.md, line {_LINES.get(name, 5)}: "
    ) as caught:
        read_blocks(f"# Title\n\nSome text.\n\n{BAD[name]}\n\nMore text.\n")
    assert caught.value.exit_code == 1


@pytest.mark.parametrize("text", ["", "\n", "Text.\n", "## Part\n\nText.\n"])
def test_a_report_starts_with_its_title(text: str) -> None:
    with pytest.raises(ReportFormError, match="^report.md, line 1: "):
        read_blocks(text)


def test_a_refusal_does_not_repeat_the_line() -> None:
    with pytest.raises(ReportFormError) as caught:
        read_blocks("# Title\n\nsecretword *here*\n")
    assert "secretword" not in str(caught.value)


@pytest.mark.parametrize("kind", ["plain", "candidate", "deviation"])
def test_every_report_that_this_package_writes_can_be_read(kind: str) -> None:
    result: CycleResult = result_of()
    made = {"plain": lambda one: one, "candidate": with_candidate, "deviation": deviation}
    text = render(made[kind](result))[REPORT_FILE]
    blocks = read_blocks(text)
    assert len(blocks) == len(text.strip("\n").split("\n\n"))
    assert {type(block) for block in blocks} == {Heading, Paragraph, Bullets, Table, Figure}


@pytest.mark.parametrize(
    "item", ["# x", "- x", "> x", "1. x", "[x] done", "| a |", "---", "    text", "text"]
)
def test_an_item_that_starts_with_a_space_is_refused(item: str) -> None:
    with pytest.raises(ReportFormError, match="^report.md, line 4: "):
        read_blocks(f"# Title\n\n- one\n-  {item}\n")


@pytest.mark.parametrize("before", ["# Title", "# Title\n\n## Part\n\n### Deep\n\n# Again"])
def test_a_heading_that_skips_a_level_is_refused(before: str) -> None:
    line = before.count("\n") + 3
    with pytest.raises(ReportFormError, match=f"^report.md, line {line}: .*level"):
        read_blocks(f"{before}\n\n### Deep\n")


def test_a_heading_can_go_back_by_any_number_of_levels() -> None:
    assert len(read_blocks("# Title\n\n## A\n\n### B\n\n# C\n\n## D\n")) == 5


@pytest.mark.parametrize("text", ["![ ](a.svg)", "![   ](a.svg)", "` `", "- ` `", "## ` `"])
def test_a_text_without_a_word_is_refused(text: str) -> None:
    with pytest.raises(ReportFormError, match="^report.md, line 3: "):
        read_blocks(f"# Title\n\n{text}\n")
