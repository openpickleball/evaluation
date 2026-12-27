# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published study of reliability fits the design in the code. Nothing here simulates a league.

Only `open-eval study --compare` checks the numbers themselves.
"""

import csv
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations.labels import CANDIDATES, LABELS, MATCHES, PRESENT, RD_ALONE
from open_evaluation.simulations.reliability_report import bin_name
from open_evaluation.simulations.reliability_study import (
    BIN_STARTS,
    CONTRASTS,
    EVERYONE,
    FALL,
    GAIN,
    LEAST_LEAGUES,
    MAPPINGS,
    OVERALL,
    SEED,
    STATED,
    TOO_FEW,
    WORLDS,
    Finding,
    cells,
    comparisons_in,
    judge,
)

PUBLISHED = Path(__file__).parents[2] / "reports" / "reliability-2026-12"
MEASURES = {"error-steps": FALL, "stated-errors": STATED, "label-comparisons": GAIN}
BOUNDS = ("low_95", "high_95", "low_corrected", "high_corrected")

type Row = dict[str, str]


def table_of(name: str) -> list[Row]:
    with (PUBLISHED / f"{name}.csv").open() as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def measures() -> dict[str, list[Row]]:
    return {name: table_of(name) for name in MEASURES}


@pytest.fixture(scope="module")
def picks() -> list[Row]:
    return table_of("picked-strengths")


@pytest.fixture(scope="module")
def report() -> str:
    return (PUBLISHED / "reliability.md").read_text()


@pytest.fixture(scope="module")
def candidates(report: str) -> list[list[str]]:
    """The cells of every row of the candidates' table."""
    _, table = report.split("\n| Candidate | Adds something in |")
    rows = table.split("\n\n")[0].splitlines()[2:]
    return [row.strip("| ").split(" | ") for row in rows]


def test_every_comparison_of_the_design_is_published_once(
    measures: dict[str, list[Row]],
) -> None:
    bins = [bin_name(at) for at in range(len(BIN_STARTS))]
    apart = cells(WORLDS)
    design = {
        "error-steps": [
            (*cell, lower, higher)
            for cell in apart
            for lower, higher in zip(bins, bins[1:], strict=False)
        ],
        "stated-errors": [
            (*cell, mapping, own) for cell in apart for mapping in MAPPINGS for own in bins
        ],
        "label-comparisons": [
            (*cell, *contrast) for cell in (*apart, (OVERALL, EVERYONE)) for contrast in CONTRASTS
        ],
    }
    # The first four columns of each file say which comparison it is.
    published = {name: [tuple(row.values())[:4] for row in measures[name]] for name in MEASURES}
    for name in MEASURES:
        assert Counter(published[name]) == Counter(design[name]), name
    assert sum(map(len, published.values())) == comparisons_in(WORLDS) == 2113


@pytest.mark.parametrize("name", MEASURES)
def test_every_published_verdict_follows_from_its_interval(
    measures: dict[str, list[Row]], name: str
) -> None:
    for row in measures[name]:
        leagues = int(row["leagues"])
        if leagues < LEAST_LEAGUES:
            assert row["verdict"] == TOO_FEW, row
            assert not any(row[column] for column in ("difference", *BOUNDS)), row
            continue
        low, high, *corrected = (float(row[column]) for column in BOUNDS)
        difference = float(row["difference"])
        found = Finding(leagues, Interval(difference, low, high), Interval(difference, *corrected))
        assert judge(found, MEASURES[name]) == row["verdict"], row


def test_the_published_report_counts_the_published_verdicts(
    measures: dict[str, list[Row]], report: str
) -> None:
    lines = report.splitlines()

    def check(start: str, name: str, own: Sequence[Row]) -> None:
        count = Counter(row["verdict"] for row in own)
        counts = " | ".join(str(count[verdict]) for verdict in MEASURES[name].every)
        assert lines.count(f"| {start} | {counts} |") == 1, (start, counts)

    check("all | all", "error-steps", measures["error-steps"])
    for mapping in MAPPINGS:
        own = [row for row in measures["stated-errors"] if row["mapping"] == mapping]
        check(f"{mapping} | all | all", "stated-errors", own)
    names = {PRESENT: "the present label", RD_ALONE: f"`{RD_ALONE}`", MATCHES: f"`{MATCHES}`"}
    for against, shown in names.items():
        own = [row for row in measures["label-comparisons"] if row["compared_with"] == against]
        together = [row for row in own if row["world"] == OVERALL]
        apart = [row for row in own if row["world"] != OVERALL]
        check(f"{shown} | all | all", "label-comparisons", apart)
        check(f"{shown} | all scenarios together | {EVERYONE}", "label-comparisons", together)


def test_the_picked_strengths_have_the_lowest_tuning_loss(
    picks: list[Row], candidates: list[list[str]]
) -> None:
    assert [(row["label"], row["candidate"]) for row in picks] == [
        (label.name, label.candidate or "") for label in LABELS
    ]
    picked = [row["label"] for row in picks if row["picked"] == "yes"]
    assert [row[0].split(" (picked from ")[0] for row in candidates] == picked
    assert len(picked) == len(CANDIDATES)
    for label, candidate in zip(picked, CANDIDATES, strict=True):
        own = {
            row["label"]: float(row["tuning_loss"])
            for row in picks
            if row["candidate"] == candidate
        }
        assert own[label] == min(own.values()), candidate


def test_a_candidate_adds_something_where_it_is_better_than_all_three(
    measures: dict[str, list[Row]], candidates: list[list[str]]
) -> None:
    better = {
        (row["world"], row["players"], row["label"], row["compared_with"])
        for row in measures["label-comparisons"]
        if row["verdict"] == GAIN.above
    }
    apart = cells(WORLDS)
    for shown, adds, *_ in candidates:
        label = shown.split(" (picked from ")[0]
        found = [
            f"{world} ({players})"
            for world, players in apart
            if all(
                (world, players, label, other) in better for other in (PRESENT, RD_ALONE, MATCHES)
            )
        ]
        where = f": {'; '.join(found)}" if found else ""
        assert adds == f"{len(found)} of {len(apart)}{where}", label


def test_the_published_report_names_the_seed_of_the_study(report: str) -> None:
    assert f"\n- Seed: {SEED}. " in report
