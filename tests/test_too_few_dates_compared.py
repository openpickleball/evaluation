# SPDX-License-Identifier: AGPL-3.0-or-later
"""The comparison with Elo speaks of the matches it compares, which can be fewer than the scored."""

from few_matches import part
from open_evaluation.cycle_report import render
from report_data import result_of
from segment_data import Played, cycle


def test_the_dates_that_are_too_few_are_those_of_the_matches_compared() -> None:
    """The default settings declined half of the matches, which are on nearly all of the dates."""
    compared = [Played(day=(12, 20, 27)[n % 3], won=n % 4 > 1) for n in range(60)]
    declined = [Played(day=11 + n % 19, won=n % 4 > 1, default=None) for n in range(60)]
    data = cycle([*compared, *declined], "none")
    result = result_of(data)
    assert len({match.played_on for match in data.scored}) == 19
    assert len({match.played_on for match in result.table.common}) == 3
    text = part(render(result)["report.md"], "In plain language")
    assert "120 matches were scored. The numbers here are for the 60 that every" in text
    assert "The scored matches are on too few" not in text
    assert (
        "The matches compared here are on too few dates to show an interval, so this report does "
        "not say which of the two predicted better."
    ) in text
