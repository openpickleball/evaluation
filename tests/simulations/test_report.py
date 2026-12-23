# SPDX-License-Identifier: AGPL-3.0-or-later
import csv
import io
from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import Config, __version__
from small import small_results

from open_evaluation.simulations.report import csv_files, markdown
from open_evaluation.simulations.summary import Band

PUBLISHED = Path(__file__).parents[2] / "reports" / "behavior-2026-11"
REAL_DATA = ("### On real data (exploratory)", "### Lopsided teams on real data (exploratory)")


@pytest.fixture(scope="module")
def text() -> str:
    return markdown(small_results())


def headings(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("#")]


def section(text: str, heading: str) -> str:
    return text.partition(f"### {heading}\n")[2].partition("\n#")[0]


def test_the_sections_are_the_published_ones_without_the_real_data(text: str) -> None:
    published = headings((PUBLISHED / "behavior.md").read_text(encoding="utf-8"))
    # The published header has a section on its provenance, and this one on how to run it again.
    expected = [line for line in published if line not in (*REAL_DATA, "## Provenance")]
    assert [line for line in headings(text) if line != "## How to reproduce"] == expected


def test_the_header_says_what_was_run_and_what_is_left_out(text: str) -> None:
    header = text.partition("## System behavior")[0]
    assert "uv run open-eval simulate --out <folder> --seed 0 --replicates 2" in header
    assert f"openpickleball-engine {__version__}" in header
    for cfg in (Config(), Config.published("v1")):
        assert cfg.parameter_fingerprint() in header
    assert "real league data" in header


def test_every_table_is_complete(text: str) -> None:
    for block in text.split("\n\n"):
        lines = block.strip().splitlines()
        if lines[0].startswith("|"):
            assert len({line.count("|") for line in lines}) == 1
            assert len(lines) > 2
            assert "None" not in block


def test_the_numbers_are_those_of_the_results(text: str) -> None:
    results = small_results()
    row = results.sandbagging.rows[0]
    drop = f"{row.drop.median:.3f} [{row.drop.p10:.3f}, {row.drop.p90:.3f}]"
    assert drop in section(text, "Sandbagging")
    slope = results.drift.slope
    assert f"{slope.median:+.3f} [{slope.p10:+.3f}, {slope.p90:+.3f}]" in section(text, "Drift")


def test_a_replicate_that_never_settles_is_reported() -> None:
    results = small_results()
    level, *others = results.convergence.levels
    first, *rest = level.within
    never = replace(level, within=(replace(first, matches=None, never=2), *rest))
    changed = replace(results, convergence=replace(results.convergence, levels=(never, *others)))
    assert "| n/a | 2 of 2 |" in section(markdown(changed), "Convergence")


def test_high_reliability_far_from_the_truth_is_pointed_out() -> None:
    results = small_results()

    def level_text(reliability: float, distance: float) -> str:
        levels = [
            replace(level, end_reliability=50.0, end_minus_true=Band(0.0, 0.0, 0.0))
            for level in results.convergence.levels
        ]
        levels[2] = replace(
            levels[2], end_reliability=reliability, end_minus_true=Band(distance, 0.0, 0.0)
        )
        convergence = replace(results.convergence, levels=tuple(levels))
        return section(markdown(replace(results, convergence=convergence)), "Convergence")

    warning = "still 0.25 or more from true skill for: high;"
    assert warning in level_text(90, -0.25)
    assert warning not in level_text(89, -0.25)
    assert warning not in level_text(90, -0.24)


def test_a_trend_is_called_inconsistent_only_when_its_range_spans_zero() -> None:
    results = small_results()

    def drift_text(slope: Band) -> str:
        return section(
            markdown(replace(results, drift=replace(results.drift, slope=slope))), "Drift"
        )

    assert "spans zero" in drift_text(Band(0.02, -0.01, 0.05))
    assert "spans zero" not in drift_text(Band(0.02, 0.01, 0.05))


def test_the_csv_files_have_the_published_columns() -> None:
    files = csv_files(small_results())
    simulated = {path.name for path in PUBLISHED.glob("*.csv") if not path.name.startswith("real-")}
    assert files.keys() == simulated
    for name, content in files.items():
        rows = list(csv.reader(io.StringIO(content)))
        published = (PUBLISHED / name).read_text(encoding="utf-8").splitlines()[0]
        assert ",".join(rows[0]) == published
        assert len({len(row) for row in rows}) == 1


def test_the_csv_files_hold_every_row() -> None:
    results = small_results()
    files = csv_files(results)
    assert files["drift.csv"].count("\n") == 1 + 14
    first = results.drift.weekly[0]
    # Nobody has 10 matches after one night of 3 rounds, so those cells are empty.
    assert files["drift.csv"].splitlines()[1] == ",".join(
        ["1"]
        + [
            f"{value:.6f}"
            for band in (first.mean_rating, first.rating_sd, first.gap)
            for value in (band.median, band.p10, band.p90)
        ]
        + [""] * 6
    )
    # Every collusion arm has 8 measures, and every closed group 6.
    assert files["padding.csv"].count("\n") == 1 + 8 * 8 + 4 * 6
