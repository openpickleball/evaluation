# SPDX-License-Identifier: AGPL-3.0-or-later
"""A code without its first separator, with more than one mark between its other groups."""

import time

import pytest

from open_evaluation.codes import looks_like_code


@pytest.mark.parametrize(
    "text",
    [
        "MABCD--0000-0101",
        "MABCD - 0000 - 0101",
        "MABCD, 0000, 0101",
        "MABCD  0000  0101",
        "mabcd\n0000\n0101",
        "PABCD--0001",
        # A year in it is no reason to leave out the whole code of a match.
        "MABCD-2027-0101",
        "mabcd--2027--0101",
    ],
)
def test_a_code_with_several_marks_is_found(text: str) -> None:
    assert looks_like_code(text)


@pytest.mark.parametrize(
    "text",
    [
        "In March 2027, 1600 matches were counted.",
        "March 2027: 1600 of them, and March 2026 - 2027",
        "The match - 1600 - 1700 in all",
        "The ridge-check-2026-11 report and check-2026",
        "In March-2027 data came late, and the event - 2027 - too",
        "from 1.0.0 to 1.1.0, on 2027-03-01, with about 1600 matches",
        "It makes 1600. When 1700 came, it stopped.",
    ],
)
def test_an_ordinary_reason_with_marks_is_no_code(text: str) -> None:
    assert not looks_like_code(text)


@pytest.mark.parametrize(
    "text",
    [
        "MABCD" + " " * 100_000,
        "MABCD" + "-" * 100_000 + "x",
        "MABCD-" * 20_000,
        "MABCD 0000 " * 20_000,
        "MABCD 0000" + " -" * 50_000,
    ],
)
def test_a_long_text_is_read_at_once(text: str) -> None:
    start = time.perf_counter()
    looks_like_code(text)
    assert time.perf_counter() - start < 1
