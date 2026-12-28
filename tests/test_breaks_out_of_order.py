# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle whose result comes after that of a later cycle has both in its running totals.

Totals of two reports that overlap in part give away the few matches that only one of them has.
"""

from datetime import timedelta

import pytest

from break_places import (
    add_second_window,
    choose_breaks,
    counts_of,
    first_only_deviates,
    kept,
    report_of,
    scored_at,
)
from open_evaluation.break_totals import BreakRecord
from open_evaluation.typed_json import decode
from score_repo import LATER, ScorePlace


def test_a_late_result_has_the_later_cycle_in_its_totals(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    choose_breaks(monkeypatch, (*range(101, 113), *range(301, 313)))
    back = first_only_deviates(scoring)
    add_second_window(scoring)
    second = scored_at(scoring, 2, LATER)
    text = report_of(scoring, second)
    assert "- Cycle 2: engine" in text and "- Cycle 1: engine" not in text
    back()
    first = scored_at(scoring, 1, LATER + timedelta(hours=2))
    text = report_of(scoring, first, 1)
    assert "- Cycle 1: engine" in text and "- Cycle 2: engine" in text
    both = [decode(BreakRecord, kept(scoring, cycle).read_bytes()) for cycle in (1, 2)]
    for place, name in enumerate(("0 to 7", "8 to 14")):
        many = sum(record.groups[place].matches for record in both)
        assert sum(counts_of(scoring, first, 1)[name]) == many
