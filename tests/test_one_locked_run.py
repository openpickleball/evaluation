# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the report of a small cycle says of its own run, beside each end of an earlier one."""

from collections.abc import Callable

import pytest

from open_evaluation import OpenEvalError
from open_evaluation.score import ScoreError
from score_repo import HISTORY, LATE, UNREADABLE, WINDOW, ScorePlace
from test_ended_cycles_scored import stop_a_run

SMALL = (*HISTORY, LATE, *WINDOW[:12])
ONE_RUN = "This is the cycle's one locked run."
ONE_FINISHED = "This is the cycle's one finished locked run."


def failed(place: ScorePlace) -> None:
    place.fail_locked()


def refused(place: ScorePlace) -> None:
    place.write_export(UNREADABLE)
    with pytest.raises(OpenEvalError):
        place.score()
    place.write_export(SMALL)


def not_pushed(place: ScorePlace) -> None:
    stop_a_run(place, "_push", ScoreError("the push failed"))


def killed(place: ScorePlace) -> None:
    stop_a_run(place, "build_cycle_data", KeyboardInterrupt())


def looked(place: ScorePlace) -> None:
    place.look()


type Before = Callable[[ScorePlace], None]


@pytest.mark.parametrize(
    ("before", "sentence"),
    [
        ((), ONE_RUN),
        ((looked,), ONE_RUN),
        ((failed,), ONE_FINISHED),
        ((refused,), ONE_FINISHED),
        ((refused, failed), ONE_FINISHED),
        ((not_pushed,), None),
        ((killed,), None),
        ((failed, not_pushed), None),
        ((refused, killed), None),
    ],
)
def test_a_small_cycle_counts_its_locked_runs(
    before: tuple[Before, ...], sentence: str | None, scoring: ScorePlace
) -> None:
    scoring.write_export(SMALL)
    for one in before:
        one(scoring)
    text = scoring.report(scoring.score().commit)
    assert "Status: locked result." in text and "fewer than 20" in text
    assert [one for one in (ONE_RUN, ONE_FINISHED) if one in text] == [sentence] * bool(sentence)
    assert ("the cycle's one" in text) == bool(sentence)


@pytest.mark.parametrize("before", [failed, not_pushed, killed])
def test_an_ordinary_report_keeps_its_sentence(before: Before, scoring: ScorePlace) -> None:
    before(scoring)
    text = scoring.report(scoring.score().commit)
    assert "This is the cycle's one result." in text
