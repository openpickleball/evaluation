# SPDX-License-Identifier: AGPL-3.0-or-later
"""A code without its first separator, and the ordinary reasons that look a little like one."""

import pytest

from open_evaluation.codes import looks_like_code


@pytest.mark.parametrize(
    "text",
    [
        "MABCD-0000-0101",
        "MABCD0000-0101",
        "MABCD-00000101",
        "mabcd 0000 0101",
        "See Mabcd_0000_0101, which was wrong.",
        "PABCD-0001",
        "(eabcd\u20130001)",
        "C0A1B-WXYZ",
    ],
)
def test_a_code_without_its_first_separator_is_found(text: str) -> None:
    assert looks_like_code(text)


@pytest.mark.parametrize(
    "text",
    [
        "Moved from 2027-03-01 to 2027-03-08",
        "from 1.0.0 to 1.1.0",
        "about 1600 matches in 2026",
        "part 2 of 2027",
        "Cycle 12 2027-03-01",
        "The match 1600 when the week began",
        "In March 2027 data came late, and in March 2027 were none.",
        "March 2027, 1600 matches",
        "March 2026-2027, and match 1000-1100 of the season",
        "The event-2027 file, the event 2027 and the chart 2027",
        "A cases 2026 list, a paper 2027 and a patch 1234",
        "A player-based check, and an event-when rule of 2027",
        "On 8 of 12 Mondays, 3 of 40 matches were late.",
        "The parameters-only release of 2027-03",
        "Merged as #1234 5678 on 2027-03-01 at 09:30 UTC",
        "The mean-2026 value and 0.0125 0.0375",
    ],
)
def test_an_ordinary_reason_is_no_code(text: str) -> None:
    assert not looks_like_code(text)
