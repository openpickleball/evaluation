# SPDX-License-Identifier: AGPL-3.0-or-later
"""Matches that joined a published total stay in every later one, whatever later code would do."""

import pytest

from break_places import (
    MUCH_LATER,
    add_second_window,
    add_third_window,
    choose_breaks,
    counts_of,
    scored_at,
)
from open_evaluation import few_batches, few_sums
from score_repo import LATER, NOW, ScorePlace


@pytest.mark.parametrize(
    ("module", "limit"), [(few_sums, "_MOST_STEPS"), (few_batches, "_MOST_CHOICES")]
)
def test_a_batch_that_joined_stays_when_a_later_search_stops_sooner(
    module: object, limit: str, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    choose_breaks(monkeypatch, (*range(101, 113), *range(301, 313)))
    first = scored_at(scoring, 1, NOW)
    assert [joined for joined, _ in counts_of(scoring, first, 1).values()] == [0, 0]
    add_second_window(scoring)
    second = counts_of(scoring, scored_at(scoring, 2, LATER))
    # Both groups waited in the first cycle, and joined in the report of the second.
    assert [waiting for _, waiting in second.values()] == [0, 0]
    assert min(joined for joined, _ in second.values()) >= 20
    add_third_window(scoring)
    monkeypatch.setattr(module, limit, 0)
    third = counts_of(scoring, scored_at(scoring, 3, MUCH_LATER), 3)
    for name, (joined, _) in second.items():
        assert third[name][0] >= joined, (name, second, third)
