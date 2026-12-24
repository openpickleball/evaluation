# SPDX-License-Identifier: AGPL-3.0-or-later
"""A reason can speak of the U.S., and still cannot hold a submitter's code."""

import time

import pytest

from open_evaluation.codes import looks_like_code


@pytest.mark.parametrize(
    "text",
    [
        "U.S. Thanksgiving week",
        "The export ran late in the U.S. (Thanksgiving).",
        "U.S. Championships in 2027",
        "u.s. government shutdown",
        "U.S. mid-December holidays",
    ],
)
def test_ordinary_words_after_an_s_are_no_code(text: str) -> None:
    assert not looks_like_code(text)


@pytest.mark.parametrize(
    "text",
    [
        "s-a1b2c3d4e5",
        "S a1b2c3d4e5",
        "s. abcdefgh12",
        "S-A1-B2-C3-D4",
        "s_abcdefghij",
        "S-abcdefgh",
        "s\u2013abcdefgh",
        "S \u2013 abcDEF12",
        "see S: abcdefghijklmnop1.",
    ],
)
def test_a_submitter_code_is_still_found(text: str) -> None:
    assert looks_like_code(text)


@pytest.mark.parametrize("text", ["S" + "-" * 40_000, "S " + "-" * 40_000, "S" + "-_" * 20_000])
def test_a_long_line_of_marks_is_read_at_once(text: str) -> None:
    start = time.perf_counter()
    assert not looks_like_code(text)
    assert time.perf_counter() - start < 1
