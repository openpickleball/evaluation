# SPDX-License-Identifier: AGPL-3.0-or-later
"""The favourite-side biases of two systems do not give the point shares of a few matches.

The sum of the two biases, or their difference, counts only the matches in which both systems have
the same favourite, or another one. The accuracies do the same with the wins (METHOD.md, 7).
"""

import csv
import io

import pytest

from group_data import grouped, with_expected
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import RALLY_DOUBLES
from open_evaluation.group_results import build_group_results
from open_evaluation.information import published_results
from open_evaluation.report_csv import csv_files
from open_evaluation.rows import Row
from open_evaluation.withheld import DEFAULTS
from report_data import FEW, result_of
from segment_data import Played

MANY = 120
SAME = [Played(chance=0.7, default=0.6, won=n % 3 > 0) for n in range(MANY)]


def shares(default: list[float], locked: list[float] | None = None) -> CycleData:
    """A group in which the chances to win agree, with these expected shares."""
    data = grouped({RALLY_DOUBLES: SAME})
    return with_expected(data, RALLY_DOUBLES, locked=locked or [0.6] * MANY, default=default)


def defaults(data: CycleData) -> Row:
    table = next(one.table for one in build_group_results(data, FEW) if one.table is not None)
    return next(row for row in table.rows if row.name == DEFAULTS)


def check(data: CycleData, *, hidden: bool) -> None:
    row = defaults(data)
    assert row.metrics["favourite_bias"].withheld is hidden
    assert row.metrics["accuracy"].withheld is row.differences["accuracy"].withheld is hidden
    # The other numbers stay, and a difference that no table has does not appear.
    others = row.metrics.keys() - {"accuracy", "favourite_bias"}
    assert not any(row.metrics[name].withheld for name in others)
    assert row.differences.keys() == {"brier", "log_loss", "accuracy"}
    assert len(published_results(data)) - len(published_results(grouped({}))) == 2 - hidden


@pytest.mark.parametrize(
    ("apart", "hidden"), [(0, False), (1, True), (19, True), (20, False), (101, True), (120, False)]
)
def test_both_numbers_go_when_the_favourites_of_the_chances_differ(
    apart: int, hidden: bool
) -> None:
    played = [
        Played(chance=0.7, default=0.4 if n < apart else 0.6, won=n % 3 > 0) for n in range(MANY)
    ]
    check(grouped({RALLY_DOUBLES: played}), hidden=hidden)


@pytest.mark.parametrize(
    ("apart", "hidden"), [(0, False), (1, True), (19, True), (20, False), (101, True), (120, False)]
)
def test_both_numbers_go_when_the_favourites_of_the_shares_differ(apart: int, hidden: bool) -> None:
    check(shares([0.4 if n < apart else 0.65 for n in range(MANY)]), hidden=hidden)


@pytest.mark.parametrize(("other", "hidden"), [(0.6, False), (0.4, True)])
def test_an_even_share_is_a_call_for_team_a(other: float, hidden: bool) -> None:
    # The bias has no even call. So 0.5 beside 0.6 is the same favourite, and beside 0.4 another.
    locked = [0.5 if n < 5 else 0.6 for n in range(MANY)]
    check(shares([other if n < 5 else 0.65 for n in range(MANY)], locked), hidden=hidden)


def test_the_file_has_the_same_rows_with_a_number_withheld() -> None:
    def rows(data: CycleData) -> list[dict[str, str]]:
        return list(csv.DictReader(io.StringIO(csv_files(result_of(data))["groups.csv"])))

    few, none = (
        rows(shares([0.4 if n < apart else 0.65 for n in range(MANY)])) for apart in (1, 0)
    )
    names = ("group", "row", "kind", "measure", "matches")
    assert [[one[name] for name in names] for one in few] == [
        [one[name] for name in names] for one in none
    ]
    assert {(one["row"], one["kind"], one["measure"]) for one in few if one["hidden"]} == {
        (DEFAULTS, "score", "accuracy"),
        (DEFAULTS, "score", "favourite_bias"),
        (DEFAULTS, "row minus locked release", "accuracy"),
    }
