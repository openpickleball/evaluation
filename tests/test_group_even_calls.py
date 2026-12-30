# SPDX-License-Identifier: AGPL-3.0-or-later
"""One rating system that calls nearly every match of a group even gives away the few others.

An even call counts half in the accuracy, whoever won. So with 99 even calls in 100 matches the
accuracy says who won the one match that is left. METHOD.md, sections 3 and 7.
"""

import csv
import io
from collections.abc import Mapping
from dataclasses import replace

import pytest

from group_data import grouped
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import SIDE_OUT_SINGLES
from open_evaluation.group_results import build_group_results
from open_evaluation.information import published_results
from open_evaluation.play_checks import build_play_checks
from open_evaluation.report_csv import csv_files
from open_evaluation.rows import Table
from open_evaluation.withheld import DEFAULTS
from report_data import COUNTS, FEW, result_of
from segment_data import Played, many_submitters
from test_cycle_report import part, report

TITLE = "Singles and rally matches"
CASES = [(0, True), (80, True), (81, False), (99, False), (100, True)]


def even(many: int, *, default: float | None = 0.6, **changes: object) -> list[Played]:
    """A hundred matches, of which the locked release calls the first ones even."""
    return [
        Played(chance=0.5 if n < many else 0.7, default=default, won=n % 3 > 0, **changes)
        for n in range(100)
    ]


def singles(played: list[Played]) -> CycleData:
    return grouped({SIDE_OUT_SINGLES: played}, [Played(submitter="A")] * 60)


def table_of(data: CycleData) -> Table | None:
    return next(
        one.table for one in build_group_results(data, FEW) if one.group is SIDE_OUT_SINGLES
    )


def rows_of_wins(data: CycleData) -> list[Mapping[str, int]]:
    return published_results(data)[len(published_results(replace(data, groups=()))) :]


@pytest.mark.parametrize("default", [0.6, None])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_group_with_a_few_calls_that_are_not_even_has_no_numbers(
    many: int, shown: bool, default: float | None
) -> None:
    data = singles(even(many, default=default))
    assert (table_of(data) is not None) is shown
    assert bool(rows_of_wins(data)) is shown


def test_who_won_does_not_decide_it() -> None:
    for many, shown in CASES:
        turned = [replace(one, won=not one.won) for one in even(many)]
        assert (table_of(singles(turned)) is not None) is shown


def test_the_matches_that_the_defaults_declined_can_be_enough() -> None:
    # On the 100 that both predicted, 10 calls are not even. On all the 140 there are 50.
    played = [*even(90), *[Played(chance=0.7, default=None, won=n % 3 > 0) for n in range(40)]]
    data = singles(played)
    table = table_of(data)
    assert len(table.common) == 140
    row = next(row for row in table.rows if row.name == DEFAULTS)
    assert all(one.withheld for one in (*row.metrics.values(), *row.differences.values()))
    assert [len(one) for one in rows_of_wins(data)] == [50]
    text = part(report(result_of(data)), TITLE)
    told = next(line for line in text.splitlines() if line.startswith("Matches: "))
    assert told.startswith("Matches: 140. The engine's defaults predicted 100 of them")
    assert "the locked release called nearly all of these alone even" in told


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_have_counts_only_when_their_own_calls_give_a_few(
    many: int, shown: bool
) -> None:
    # An even call has the same Brier score and log loss too, whoever won.
    played = [replace(one, chance=0.7, default=one.chance) for one in even(many)]
    data = singles(played)
    table = table_of(data)
    assert len(table.common) == 100
    row = next(row for row in table.rows if row.name == DEFAULTS)
    assert row.metrics["brier"].withheld is row.metrics["log_loss"].withheld is not shown
    if not shown:
        text = part(report(result_of(data)), TITLE)
        assert "they called nearly all of these even" in text


@pytest.mark.parametrize(("many", "withheld"), [(99, None), (100, "few_apart")])
def test_the_share_of_the_submitting_team_follows_the_same_rule(
    many: int, withheld: str | None
) -> None:
    # Players submitted 90 of the 100 singles, so the numbers of singles would leave 10.
    played = [replace(one, submitter="A" if n < 90 else None) for n, one in enumerate(even(many))]
    team = build_play_checks(many_submitters(singles(played)), COUNTS).submitting_team
    assert team.withheld == withheld


def test_the_report_gives_the_reason_and_the_file_only_counts() -> None:
    result = result_of(singles(even(99)))
    for title in (TITLE, "Limitations"):
        [said] = [
            one
            for one in part(report(result), title).replace("\n", " ").split(". ")
            if "has no result for side-out singles" in one
        ]
        assert "the locked release called nearly all of its matches even" in said
        assert "fewer than" not in said
    assert "\n### " not in part(report(result), TITLE)
    rows = [
        row
        for row in csv.DictReader(io.StringIO(csv_files(result)["groups.csv"]))
        if row["group"] == "side-out singles"
    ]
    assert {row["kind"] for row in rows} == {"count"}
    assert [row["matches"] for row in rows if row["measure"] == "scored"] == ["100"]
