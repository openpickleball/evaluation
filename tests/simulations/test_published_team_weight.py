# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published study of the team weight follows from its own table of the leagues.

Nothing here simulates a league. Only `open-eval study --compare` checks the leagues themselves.
"""

import csv
from collections import Counter
from functools import cache
from pathlib import Path

import pytest

from open_evaluation import weight_fit
from open_evaluation.intervals import Interval
from open_evaluation.simulations.weight_leagues import TRUE_WEIGHTS, WORLDS
from open_evaluation.simulations.weight_report import CSV_NAMES, FIGURE, csv_files, markdown
from open_evaluation.simulations.weight_study import (
    SEED,
    SIZES,
    Decider,
    Finding,
    Look,
    WeightResults,
    failing_cells,
    false_alarm_rows,
    finding_rows,
    offer_by_date,
    repeated_rows,
)
from open_evaluation.weight_fit import GridFit, WeightFit

REPOSITORY = Path(__file__).parents[2]
PUBLISHED = REPOSITORY / "reports" / "team-weight-2026-12"
COMPRESSED = "compressed weak end"

type Row = dict[str, str]


def number(text: str) -> float | None:
    return float(text) if text else None


def interval(row: Row, name: str) -> Interval | None:
    if not row[f"{name}_low"]:
        return None
    return Interval(float(row["fit"]), float(row[f"{name}_low"]), float(row[f"{name}_high"]))


def look_of(row: Row) -> Look:
    found = WeightFit(
        matches=int(row["scored"]),
        dates=int(row["dates"]),
        losses=(),
        best=number(row["best"]),
        fit=number(row["fit"]),
        two_way=interval(row, "two_way"),
        by_date=interval(row, "date"),
        other_k=None,
        offered=number(row["offered"]),
        reason=row["reason"] or None,  # type: ignore[arg-type]
    )
    return Look(
        world=row["world"],
        weight=row["true_weight"],
        league=int(row["league"]),
        size=int(row["matches"]),
        found=found,
        offered_by_date=number(row["offered_by_date"]),
        weaker=float(row["weaker_half"]),
        stronger=float(row["stronger_half"]),
    )


@cache
def published() -> WeightResults:
    with (PUBLISHED / "leagues.csv").open() as file:
        looks = tuple(look_of(row) for row in csv.DictReader(file))
    return WeightResults(SEED, SIZES, WORLDS, TRUE_WEIGHTS, looks)


@pytest.fixture(scope="module")
def report() -> str:
    return (PUBLISHED / "team-weight.md").read_text()


def test_every_league_of_the_design_is_published_once() -> None:
    design = [
        (world.name, weight, league, size)
        for world in WORLDS
        for weight in TRUE_WEIGHTS
        for league in range(SIZES.leagues)
        for size in SIZES.matches
    ]
    looks = published().looks
    assert Counter((one.world, one.weight, one.league, one.size) for one in looks) == Counter(
        design
    )
    assert len(looks) == 21_000
    assert {path.name for path in PUBLISHED.iterdir()} == {*CSV_NAMES, FIGURE, "team-weight.md"}


def test_every_offer_follows_from_the_rule_of_the_command() -> None:
    for look in published().looks:
        found = look.found
        grid = GridFit((), found.best, found.fit, None)
        assert weight_fit.verdict(found.matches, grid, found.two_way) == (
            found.offered,
            found.reason,
        ), look
        assert offer_by_date(found) == look.offered_by_date, look


def test_every_other_file_follows_from_the_leagues() -> None:
    files = csv_files(published())
    assert files.keys() == set(CSV_NAMES)
    for name, text in files.items():
        assert text == (PUBLISHED / name).read_text(), name


def test_every_table_of_the_report_follows_from_the_leagues(report: str) -> None:
    tables = [line for line in report.splitlines() if line.startswith("|")]
    assert len(tables) > 300
    assert tables == [line for line in markdown(published()).splitlines() if line.startswith("|")]


def test_the_report_names_the_fixed_seed_and_the_outcome(report: str) -> None:
    assert f"\n- Seed: {SEED}. " in report
    assert "**The bar fails.**" in report and "**The bar holds.**" not in report


def test_the_warning_and_the_guides_have_the_published_rates() -> None:
    """What the command, the README and the runbook say is what the study measured."""
    results = published()
    [failing] = failing_cells(results)
    assert (failing.world, failing.size, failing.rate.count) == (COMPRESSED, 6400, 33)
    others = [row for row in false_alarm_rows(results) if row.world != COMPRESSED]
    looks = {
        row.world: row.rate for row in repeated_rows(results) if row.decider is Decider.TWO_WAY
    }
    assert {row.rate.count for row in others} == {0}
    assert {rate.count for world, rate in looks.items() if world != COMPRESSED} == {0}
    one, five = failing.rate.share, looks[COMPRESSED].share
    assert one is not None and five is not None
    rates = f"in {one:.1%} of the leagues for one fit and {five:.1%} for five looks"
    assert rates in weight_fit.WARNINGS[1]
    assert rates in (REPOSITORY / "RUNBOOK.md").read_text()
    readme = (REPOSITORY / "README.md").read_text()
    for rate in (failing.rate, looks[COMPRESSED]):
        ends = rate.interval
        assert ends is not None
        assert f"{rate.share:.1%} " in readme and f"{ends.low:.1%} to {ends.high:.1%}" in readme
    missed = {
        (row.weight, row.size) for row in finding_rows(results) if row.finding is Finding.MISSED
    }
    assert missed == {("0.58", size) for size in SIZES.matches} | {
        ("2/3", size) for size in SIZES.matches[:-1]
    }
