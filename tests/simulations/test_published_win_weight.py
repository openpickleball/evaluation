# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published study of win_weight and bridge weights fits the design in the code.

Nothing here simulates a league. Only `open-eval study --compare` checks the numbers themselves.
"""

import csv
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations.reading_rule import Answer, Count, read_outcomes
from open_evaluation.simulations.study import Verdict, verdict
from open_evaluation.simulations.win_weight_report import MARK, setting_name
from open_evaluation.simulations.win_weight_study import (
    BRIDGE_CONTROLS,
    PARTS,
    PRESENT,
    SEED,
    SIZES,
    WIN_WEIGHTS,
    ContrastRow,
    comparisons_in,
    measures_of,
)

PUBLISHED = Path(__file__).parents[2] / "reports" / "win-weight-and-bridges-2026-12"
BARS = {
    measure.name: measure.bar
    for part in PARTS
    for world in part.worlds
    for measure in measures_of(world)
}
SETTINGS = {setting.name: setting for part in PARTS for setting in part.settings}

type Row = dict[str, str]


def table_of(name: str) -> list[Row]:
    with (PUBLISHED / f"{name}.csv").open() as file:
        return list(csv.DictReader(file))


def intervals(row: Row) -> tuple[Interval, Interval]:
    """The 95% interval of a comparison, and the corrected one."""
    difference = float(row["difference"])
    return (
        Interval(difference, float(row["low_95"]), float(row["high_95"])),
        Interval(difference, float(row["low_corrected"]), float(row["high_corrected"])),
    )


def listed(counts: Iterable[Count]) -> str:
    return "; ".join(f"{count.name} in {count.worlds} of {count.of}" for count in counts)


@pytest.fixture(scope="module")
def comparisons() -> list[Row]:
    return table_of("comparisons")


@pytest.fixture(scope="module")
def report() -> str:
    return (PUBLISHED / "win-weight-and-bridges.md").read_text()


def test_every_comparison_of_the_design_is_published_once(comparisons: list[Row]) -> None:
    design = [
        (part.name, world.name, setting.name, against, measure.name)
        for part in PARTS
        for world in part.worlds
        for measure in measures_of(world)
        for setting in part.settings
        if setting.name != PRESENT
        for against in (PRESENT, BRIDGE_CONTROLS.get(setting.name))
        if against
    ]
    columns = ("part", "world", "setting", "compared_with", "measure")
    published = Counter(tuple(row[column] for column in columns) for row in comparisons)
    assert published == Counter(design)
    assert len(comparisons) == comparisons_in(PARTS) == 2128


def test_every_published_verdict_follows_from_its_interval(comparisons: list[Row]) -> None:
    for row in comparisons:
        assert int(row["leagues"]) == SIZES.test, row
        inner, corrected = intervals(row)
        assert corrected.low <= inner.low <= inner.high <= corrected.high, row
        assert verdict(corrected, BARS[row["measure"]]) == row["verdict"], row


def test_every_published_outcome_follows_from_the_verdicts(
    comparisons: list[Row], report: str
) -> None:
    rows = [
        ContrastRow(
            row["part"],
            row["world"],
            row["setting"],
            row["compared_with"],
            row["measure"],
            int(row["leagues"]),
            *intervals(row),
            Verdict(row["verdict"]),
        )
        for row in comparisons
    ]
    outcomes = read_outcomes(rows, PARTS)
    published = table_of("outcomes")
    assert [own.setting for own in outcomes] == [*WIN_WEIGHTS, *BRIDGE_CONTROLS]
    assert published == [
        {
            "setting": own.setting,
            "needs_exception": "yes" if SETTINGS[own.setting].exception else "no",
            "outcome": own.answer,
            "both_held": "yes" if own.both else "no",
            "routes": listed(own.routes),
            "toward": listed(own.held),
            "away": listed(own.against),
            "worse_somewhere": listed(own.worse),
            "closed_by_k_controls_only": listed(own.same_by_k),
            "not_settled": str(own.not_settled),
            "verdicts": str(own.verdicts),
        }
        for own in outcomes
    ]
    lines = report.splitlines()
    for own in outcomes:
        cells = (setting_name(own.setting), f"**{own.answer}**")
        assert f"| {' | '.join(cells)} | {own.not_settled} of {own.verdicts} |" in lines
        (decided,) = [
            line.strip("| ").split(" | ")
            for line in lines
            if line.startswith(f"| {setting_name(own.setting)} | {own.answer} | ")
        ]
        assert (listed(own.worse) or "nothing") in decided
        assert (listed(own.against) or "nothing") in decided
    toward = sum(own.answer is Answer.TOWARD for own in outcomes)
    assert f"{toward} of the {len(outcomes)} settings tried came out as" in report


def test_the_published_report_names_the_fixed_seed_and_leagues(report: str) -> None:
    assert f"\n- Seed: {SEED}. " in report
    last = SIZES.tuning + SIZES.test - 1
    assert f"Leagues {SIZES.tuning} to {last} are the test leagues" in report


def test_every_setting_that_needs_an_exception_is_marked(report: str) -> None:
    seen = 0
    for path in PUBLISHED.glob("*.csv"):
        for row in table_of(path.stem):
            for column, mark in (
                ("setting", "needs_exception"),
                ("compared_with", "compared_with_needs_exception"),
            ):
                if name := row.get(column):
                    seen += 1
                    assert row[mark] == ("yes" if SETTINGS[name].exception else "no"), row
    assert seen > 2 * 2128
    for setting in SETTINGS.values():
        if setting.exception:
            assert report.count(f"`{setting.name}`") == report.count(f"`{setting.name}` {MARK}")
