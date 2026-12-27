# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published study fits the design in the code. Nothing here simulates a league.

Only `open-eval study --compare` checks the numbers themselves.
"""

import csv
from collections import Counter
from pathlib import Path

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations.self_reported import PARTS
from open_evaluation.simulations.study import BASES, comparisons_in, verdict

PUBLISHED = Path(__file__).parents[2] / "reports" / "self-reported-2026-12"
MEASURES = ("main", "second")


@pytest.fixture(scope="module")
def comparisons() -> list[dict[str, str]]:
    with (PUBLISHED / "comparisons.csv").open() as file:
        return list(csv.DictReader(file))


def test_every_comparison_of_the_design_is_published_once(
    comparisons: list[dict[str, str]],
) -> None:
    columns = ("part", "world", "base", "scored_on", "setting", "measure")
    design = {
        (part.name, world.name, base.name, place, setting.name, measure)
        for part in PARTS
        for world in part.worlds
        for base in BASES
        for place in world.places
        for setting in part.settings[1:]
        for measure in MEASURES
    }
    assert Counter(tuple(row[column] for column in columns) for row in comparisons) == Counter(
        design
    )
    assert len(comparisons) == comparisons_in(PARTS)


def test_every_published_verdict_follows_from_its_interval(
    comparisons: list[dict[str, str]],
) -> None:
    for row in comparisons:
        interval = Interval(
            float(row["difference"]), float(row["low_corrected"]), float(row["high_corrected"])
        )
        assert verdict(interval) == row["verdict"], row


def test_the_published_report_counts_the_published_verdicts(
    comparisons: list[dict[str, str]],
) -> None:
    lines = (PUBLISHED / "self-reported.md").read_text().splitlines()
    for measure in MEASURES:
        count = Counter(row["verdict"] for row in comparisons if row["measure"] == measure)
        kinds = ("better", "worse", "no material difference", "not settled")
        cells = " | ".join(str(count[kind]) for kind in kinds)
        assert f"| {measure} | {cells} |" in lines
