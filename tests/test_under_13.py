# SPDX-License-Identifier: AGPL-3.0-or-later
"""A match that a player's removal for being under 13 took is in the counts of the report."""

from dataclasses import replace

import pytest

from notes_repo import deviations_part
from open_evaluation.deviations import Deviations, PreviousWindow
from report_data import result_of
from score_repo import CANCELLED, HISTORY, LATE, WINDOW, ScorePlace
from test_cycle_report import report

UNDER_13 = (
    "The matches that no longer count or were removed include any that was left out because a "
    "player in it was removed for being under 13."
)
GONE, SAME = PreviousWindow(1, 1, 2, True), PreviousWindow(1, 0, 2, True)


def flat(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ({"history_added": 1, "history_removed": 1}, True),
        ({"history_added": 1, "history_removed": 0}, False),
        ({"previous_window": GONE}, True),
        ({"previous_window": SAME}, False),
        ({"previous_window": SAME, "older_windows": (GONE,)}, True),
        ({"previous_window": SAME, "older_windows": (SAME,)}, False),
    ],
)
def test_it_is_said_once_when_a_match_is_gone(changes: dict[str, object], said: bool) -> None:
    result = result_of()
    found: Deviations = replace(result.deviations, **changes)
    part = flat(deviations_part(report(replace(result, deviations=found))))
    assert part.count(UNDER_13) == said


def test_the_report_of_a_score_says_it(scoring: ScorePlace) -> None:
    """The history has one match less than at the lock."""
    assert UNDER_13 in flat(scoring.report(scoring.score().commit))


def test_the_report_of_a_score_without_a_lost_match_does_not(scoring: ScorePlace) -> None:
    scoring.write_export((*HISTORY, CANCELLED, LATE, *WINDOW))
    text = flat(scoring.report(scoring.score().commit))
    assert " 0 removed." in text
    assert "under 13" not in text
