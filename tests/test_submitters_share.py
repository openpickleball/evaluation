# SPDX-License-Identifier: AGPL-3.0-or-later
"""The share won by the submitting team tells nothing about one player or a few matches."""

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import replace

import pytest

from conftest import engine_match
from open_evaluation.cycle_data import CycleData
from open_evaluation.play_checks import build_play_checks
from open_evaluation.report_csv import csv_files
from report_data import COUNTS, result_of
from score_data import cycle_of
from test_cycle_report import part, report


def data_with(submitters: Sequence[int], scored: range) -> CycleData:
    """A window with one match for each submitter in the list, of which some are scored.

    Player n of the list submits a match against players that no other match has.
    """
    matches = [
        engine_match(
            number,
            day=11 + number % 20,
            a=(one, 1000 + 3 * number),
            b=(1001 + 3 * number, 1002 + 3 * number),
            games=((5, 11),) if number % 4 == 0 else ((11, 5),),
        )
        for number, one in enumerate(submitters)
    ]
    data = cycle_of(matches)
    chosen = tuple(data.ledger[place] for place in scored)
    return replace(data, eligible_window=chosen, scored=chosen)


def share_of(data: CycleData) -> float | None:
    return build_play_checks(data, (), COUNTS).submitting_team.share_won


@pytest.mark.parametrize(
    ("submitters", "shown"),
    [
        ([1] * 40, False),
        ([*range(1, 20), *[19] * 20], False),
        ([*range(1, 21), *[20] * 20], True),
        (list(range(1, 41)), True),
    ],
)
def test_the_share_needs_20_different_submitters(submitters: list[int], shown: bool) -> None:
    assert (share_of(data_with(submitters, range(0))) is not None) is shown


@pytest.mark.parametrize(
    ("scored", "shown"),
    [
        # So many of the 45 matches are not scored: none, 1, 19, 20 and all.
        (range(45), True),
        (range(44), False),
        (range(26), False),
        (range(25), True),
        (range(0), True),
    ],
)
def test_the_share_does_not_give_away_the_matches_that_were_not_scored(
    scored: range, shown: bool
) -> None:
    assert (share_of(data_with(range(1, 46), scored)) is not None) is shown


@pytest.mark.parametrize(("apart", "shown"), [(0, True), (3, False), (10, False), (20, True)])
def test_scored_matches_that_nobody_who_played_submitted_count_too(apart: int, shown: bool) -> None:
    data = data_with(range(1, 71), range(70))
    # The first ones came from someone who did not play.
    records = tuple(
        replace(one, submitter="S-invented-desk", submitter_team=None) if place < apart else one
        for place, one in enumerate(data.records)
    )
    assert (share_of(replace(data, records=records)) is not None) is shown


@pytest.mark.parametrize(
    ("submitters", "scored", "reason"),
    [
        ([1] * 40, range(40), "fewer than 20 different players"),
        (list(range(1, 46)), range(41), "a few matches"),
    ],
)
def test_the_report_says_why_the_share_is_left_out(
    submitters: list[int], scored: range, reason: str
) -> None:
    result = result_of(data_with(submitters, scored))
    [line] = re.findall(
        r"^- (Matches submitted by a user who played.*)$",
        part(report(result), "Self-submitted play"),
        re.M,
    )
    assert reason in line
    assert "%" not in line and "fewer than 20 matches" not in line
    # The only numbers are the count of these matches and the limit of the rule.
    assert set(re.findall(r"\d+", line)) <= {str(len(submitters)), "20"}
    rows = csv.DictReader(io.StringIO(csv_files(result)["information.csv"]))
    [row] = [one for one in rows if one["table"] == "submitting_team"]
    assert (row["count"], row["value"], row["hidden"]) == (str(len(submitters)), "", "withheld")
