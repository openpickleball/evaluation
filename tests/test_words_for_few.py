# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says beside few matches is true, and two tables together give nothing away."""

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import replace

import pytest

from few_matches import Published, Publisher, few_cycle, make_parts, part
from open_evaluation.cycle_data import CycleData
from score_repo import HISTORY, LATE, WINDOW, ScorePlace, copy_scoring
from test_report_sums import submitted

BASELINES = "The locked release against the baselines"
FEW_RESULTS = "would give the results of"


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("words")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


# The share of the submitting team.


def share_of(found: Published) -> tuple[int, bool]:
    table = csv.DictReader(io.StringIO(found.files["information.csv"]))
    [line] = [one for one in table if one["table"] == "submitting_team"]
    return int(line["count"]), bool(line["value"])


def with_submissions(declined: int, count: int) -> CycleData:
    """The defaults declined the last matches of 60, and players submitted this many of the last."""
    data = few_cycle(60, default=range(60 - declined, 60))
    return replace(data, records=submitted(data, 60 - count))


@pytest.mark.parametrize(
    ("declined", "count", "shown"),
    [
        (20, 20, True),  # exactly those that the defaults declined, so nothing is left
        (20, 21, False),
        (20, 39, False),
        (20, 40, True),
        (30, 29, False),
        (30, 20, False),
        (19, 21, True),  # the defaults have counts only, so no table is without these
        (0, 30, True),
    ],
)
def test_the_share_beside_the_matches_that_the_defaults_declined(
    declined: int, count: int, shown: bool, publisher: Publisher
) -> None:
    """The bins of all scored matches less those of the common set are the declined ones."""
    found = publisher(with_submissions(declined, count))
    assert share_of(found) == (count, shown)
    if not shown:
        assert "almost the same matches as those that the engine's defaults declined" in found.text


# The table of the baselines.


@pytest.mark.parametrize("deviation", [False, True])
def test_the_rows_beside_the_defaults_with_counts_only(
    deviation: bool, publisher: Publisher
) -> None:
    text = part(publisher(few_cycle(60, default=range(3)), deviation=deviation).text, BASELINES)
    assert "every row could predict" not in text
    assert "Matches: 60, all the scored matches." in text
    assert "Every row is scored on them but Engine defaults, which has counts only." in text
    assert "57 scored matches predicted and 3 declined" in text and FEW_RESULTS in text


@pytest.mark.parametrize("declined", [0, 20])
def test_the_rows_beside_the_defaults_with_numbers(declined: int, publisher: Publisher) -> None:
    text = part(publisher(few_cycle(60, default=range(declined))).text, BASELINES)
    assert f"Matches: {60 - declined}. Every row is scored on the same ones" in text


# A system that predicted none of the scored matches.


@pytest.mark.parametrize("deviation", [False, True])
def test_a_candidate_that_predicted_nothing_has_nothing_to_withhold(
    deviation: bool, publisher: Publisher
) -> None:
    found = publisher(few_cycle(60, candidate=range(60)), deviation=deviation)
    for title in ("Criteria", "The candidate against the locked release"):
        text = part(found.text, title)
        assert (
            "The candidate has no numbers, because it predicted none of the scored matches." in text
        )
    assert FEW_RESULTS not in found.text
    assert "Its numbers are withheld" not in found.text
    one = publisher(few_cycle(60, candidate=range(1, 60)), deviation=deviation)
    assert "it predicted fewer than 20 of the scored matches" in one.text


def test_defaults_that_predicted_nothing_have_nothing_to_withhold(publisher: Publisher) -> None:
    found = publisher(few_cycle(60, default=range(60)))
    text = part(found.text, BASELINES)
    assert "Engine defaults: no numbers. Counts only: 0 scored matches predicted" in text
    assert FEW_RESULTS not in text and "withheld" not in text
    assert ">withheld</text>" not in found.files["differences.svg"]


# Fewer than 20 scored matches.


@pytest.mark.parametrize("candidate", [None, ()])
def test_a_small_report_speaks_of_no_numbers(
    candidate: tuple[int, ...] | None, publisher: Publisher
) -> None:
    data = few_cycle(19, candidate=candidate)
    locked, again = (publisher(data, deviation=one).text for one in (False, True))
    assert "This is the cycle's one locked run." in locked and "one result" not in locked
    summary = part(again, "In plain language")
    assert "its numbers" not in summary
    assert "This was not the planned run of the cycle. It decides nothing." in summary
    ordinary = publisher(few_cycle(20, candidate=candidate), deviation=True).text
    assert "so its numbers are evidence only. They decide nothing." in ordinary


def test_a_small_report_does_not_say_that_a_baseline_was_tuned(scoring: ScorePlace) -> None:
    """LATE came into the history after the lock, and only the ordinary report has baselines."""
    scoring.write_export((*HISTORY, LATE, *WINDOW[:12]))
    small = scoring.report(scoring.score().commit)
    scoring.write_export((*HISTORY, LATE, *WINDOW))
    again = scoring.score(deviation="All matches.")
    ordinary = scoring.report(again.commit, folder="cycles/01/deviation-1")
    for text in (small, ordinary):
        assert re.search(r"History matches since the lock: 1 added", text)
    assert "The locked release used the history of the final export" in small
    assert "baselines" not in part(small, "Deviations")
    assert "Ratings and tuned baselines use the history of the final export" in ordinary
