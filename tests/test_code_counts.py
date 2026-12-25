# SPDX-License-Identifier: AGPL-3.0-or-later
"""Counts of matches after a word of five letters, which have the form of a match's code."""

import pytest

from open_evaluation.codes import looks_like_code

COUNTS = [
    "It makes 1600, 1700 and 1800 matches.",
    "March 1600, 1700",
    "In March, 1200, 1300 and 1400 matches counted",
    "makes 1600 2026 matches",
    "It makes 1600; 1700 were late.",
    "This means 1600 / 1700.",
]


@pytest.mark.parametrize("text", COUNTS)
def test_counts_after_a_word_are_no_code(text: str) -> None:
    assert not looks_like_code(text)


@pytest.mark.parametrize("text", COUNTS)
@pytest.mark.parametrize(
    "code", ["MABCD 0000 0101", "MABCD, 0000, 0101", "MABCD-1234-5678", "M-ABCD-1234-5678"]
)
def test_counts_do_not_hide_a_code_after_them(text: str, code: str) -> None:
    for between in (" ", ", ", " and then "):
        assert looks_like_code(f"{text}{between}{code}")


@pytest.mark.parametrize(
    "text",
    [
        "MABCD-1234-5678",
        "mabcd--1234--5678",
        # A number of a count does not start with 0, and a word has no digit.
        "MABCD 0123 4567",
        "MABCD, 1234, 0567",
        "MAB1D 1234 5678",
        "MABCD 1234 5A78",
    ],
)
def test_what_is_no_count_is_still_found(text: str) -> None:
    assert looks_like_code(text)
