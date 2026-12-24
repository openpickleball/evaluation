# SPDX-License-Identifier: AGPL-3.0-or-later
import re

import pytest

from open_evaluation.report_text import (
    bold,
    bullets,
    code,
    document,
    escape_outside,
    heading,
    image,
    paragraph,
    table,
)

HOSTILE = (
    "a | b",
    "back\\slash \\| pipe",
    "`code` and ``more``",
    "<img src=x onerror=y> <!-- hidden",
    "[x](y)",
    "![x](y)",
    "[x]: http://example.org",
    "# heading",
    "- item",
    "+ item",
    "* item",
    "> quote",
    "1. item",
    "2) item",
    "---",
    "===",
    "one\n\n# two\r\n- three\u2028four\x0bfive\x85six",
    "see https://example.org/x or HTTP://EXAMPLE.ORG",
    "see www.example.org or WWW.example.org",
    "ask @name or name@example.org",
    "**bold** __bold__ _x_ ~~gone~~",
    "&lt;b&gt; &#35;",
    "$x$",
    "\u202eturned \u200bround",
    "lone \ud800 surrogate",
)
_ESCAPED = re.compile(r"\\([!-/:-@\[-`{-~])")


def shown(text: str) -> str:
    """What a reader sees of a text in which every mark is escaped."""
    return _ESCAPED.sub(r"\1", text)


def live(text: str) -> str:
    """The text without its escaped marks, which is what can still be markup."""
    return _ESCAPED.sub("", text)


@pytest.mark.parametrize("text", HOSTILE)
def test_outside_text_cannot_become_markup(text: str) -> None:
    found = escape_outside(text)
    assert len(found.splitlines()) == 1
    assert found.isprintable()
    found.encode()
    assert not re.search(r"[\\`*_\[\]<>#!|~&$]", live(found))
    assert not re.match(r"\s*(?:[-+=]|\d+[.)])", found)


@pytest.mark.parametrize("text", HOSTILE)
def test_outside_text_cannot_become_a_link_or_a_mention(text: str) -> None:
    # Some readers look for links after the escapes are gone, so what is shown counts.
    found = shown(escape_outside(text))
    assert "@" not in found
    assert not re.search(r"://", found)
    assert not re.search(r"www\.\S", found, re.IGNORECASE)


def test_plain_outside_text_stays_as_it_is() -> None:
    text = "The export failed on 3 of 400 rows (see the log), so it's fixed: well-known, 50%."
    assert escape_outside(text) == text


def test_outside_text_still_reads_as_written() -> None:
    assert shown(escape_outside("a|b `c` #1\nnext")) == "a|b `c` #1 next"
    assert escape_outside("ask @name") == "ask (at)name"
    assert escape_outside("https://example.org") == "https: //example.org"
    assert escape_outside("fo\u200bo") == "foo"
    assert escape_outside("12. x") == "12\\. x"
    assert escape_outside("-1 point") == "\\-1 point"


def test_outside_text_with_nothing_to_show_says_so() -> None:
    for text in ("", " \n", "\u200b"):
        assert escape_outside(text) == "(no readable text)"


def test_the_blocks() -> None:
    assert heading(2, "Results") == "## Results"
    assert paragraph("One.", "Two.") == "One. Two."
    assert bullets(["a", "b"]) == "- a\n- b"
    assert table(("A", "B"), [("1", "2"), ("x\\|y", "4")]) == (
        "| A | B |\n| --- | --- |\n| 1 | 2 |\n| x\\|y | 4 |"
    )
    assert image("What it shows", "a.svg") == "![What it shows](a.svg)"
    assert code("v1") == "`v1`"
    assert bold("Status") == "**Status**"
    assert document(["# A", "b"]) == "# A\n\nb\n"


def test_a_block_that_would_be_read_as_another_one_is_refused() -> None:
    for make in (
        lambda: heading(4, "Too deep"),
        lambda: heading(1, "two\nlines"),
        lambda: paragraph("two\nlines"),
        lambda: paragraph("- a list"),
        lambda: paragraph("# a heading"),
        lambda: bullets([]),
        lambda: bullets(["two\nlines"]),
        lambda: table(("A", "B"), [("1",)]),
        lambda: table(("A",), [("1 | 2",)]),
        lambda: table(("A",), []),
        lambda: image("a]b", "a.svg"),
        lambda: image("a", "a b.svg"),
        lambda: code("a`b"),
    ):
        with pytest.raises(ValueError):
            make()
