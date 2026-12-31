# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published match-count study has every cell of its design. Nothing here plays a league."""

import csv
from pathlib import Path

from open_evaluation.simulations import match_count_study as study

FOLDER = Path(__file__).parents[2] / "reports" / "match-counts-2026-12"


def test_every_cell_has_all_of_its_leagues():
    with (FOLDER / "cells.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    assert {int(row["leagues"]) for row in rows} == {study.Sizes().leagues}
    means = 2 * (len(study.GRID) - 1)
    retune = means + len(study.EDGES) * len(study.TEST_SIZES) + len(study.FIT_SIZES)
    gate = 5 * len(study.GATE_SIZES)
    assert len(rows) == (
        len(study.RETUNE_WORLDS) * retune
        + len(study.VARIETY_WORLDS) * means
        + len(study.GATE_WORLDS) * len(study.GATE_GROUPS) * gate
    )


def test_the_report_names_the_seed_of_the_design():
    text = (FOLDER / "match-counts.md").read_text()
    assert f"Seed {study.SEED}, {study.Sizes().leagues} leagues" in text
