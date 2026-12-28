# SPDX-License-Identifier: AGPL-3.0-or-later
"""On 3 dates or fewer the report says why a candidate has no interval, and what follows."""

from collections.abc import Iterator
from dataclasses import replace

import pytest

from few_matches import Publisher, part
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring
from segment_data import Played, cycle, many_submitters

WHY = (
    "The matches that both sides predicted are on 3 dates or fewer, so no interval was worked out."
)
FOLLOWS = "A criterion that needs one does not pass."


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("three")))


def both_on(dates: int) -> CycleData:
    """Both sides predicted 60 matches on so many dates. The candidate declined 60 on 30 dates."""
    both = [Played(day=11 + n % dates, won=n % 3 > 0, candidate=0.8) for n in range(60)]
    declined = [Played(day=11 + n % 30, won=n % 3 > 0, candidate=None) for n in range(60)]
    data = many_submitters(cycle([*both, *declined]))
    ratings = {form: {} for form in ("doubles", "singles")}
    return replace(
        data,
        locked_version="1.1.0",
        candidate_settings=without_labels(data.cfg.to_dict()),
        locked_ratings=ratings,
        candidate_ratings=ratings,
    )


@pytest.mark.parametrize("deviation", [False, True])
@pytest.mark.parametrize("dates", [1, 3, 4])
def test_the_criteria_say_when_no_interval_was_worked_out(
    dates: int, deviation: bool, publisher: Publisher
) -> None:
    found = publisher(both_on(dates), deviation=deviation)
    assert len({match.played_on for match in found.result.data.scored}) == 30
    assert not found.result.comparison.withheld
    criteria = part(found.text, "Criteria")
    assert (WHY in criteria) is (dates <= 3)
    assert (FOLLOWS in criteria) is (dates <= 3 and not deviation)
