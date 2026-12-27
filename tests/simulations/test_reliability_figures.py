# SPDX-License-Identifier: AGPL-3.0-or-later
import math
import re
from dataclasses import replace
from pathlib import Path

import pytest
from small_reliability import ABOVE, FEW, WITHIN, made_up, small_reliability

from open_evaluation.simulations.reliability_figures import (
    draw_reliability_figures,
    errors_by_label,
    stated_errors,
)
from open_evaluation.simulations.reliability_report import markdown
from open_evaluation.simulations.reliability_study import SPECIAL


def test_the_figures_are_those_that_the_report_shows(tmp_path: Path) -> None:
    results = small_reliability()
    drawn = draw_reliability_figures(results, tmp_path)
    assert drawn == re.findall(r"!\[[^\]]+\]\(([^)]+)\)", markdown(results))
    assert {path.name for path in tmp_path.iterdir()} == set(drawn)
    for path in tmp_path.iterdir():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(FileExistsError):
        draw_reliability_figures(results, tmp_path)


def test_every_world_has_a_panel_with_a_line_for_each_kind_of_player() -> None:
    results = made_up()
    results = replace(
        results,
        bins=[
            replace(r, error=None if r.kind == SPECIAL and r.bin == 6 else 0.1)
            for r in results.bins
        ],
    )
    panels = errors_by_label(results).axes
    assert [ax.get_title() for ax in panels] == [*results.scenarios, *results.others]
    lines = [line.get_ydata() for ax in panels for line in ax.lines if line.get_linestyle() == "-"]
    assert len(lines) == 26
    assert sum(math.isnan(line[6]) for line in lines) == 10


def test_a_bin_with_too_few_leagues_is_hollow_and_not_connected() -> None:
    results = made_up()
    few = [replace(row, leagues=49) if row.bin == 2 else row for row in results.bins]
    figure = errors_by_label(replace(results, bins=few))
    assert "hollow" in figure.get_suptitle() and "fewer than 50" in figure.get_suptitle()
    for ax, count in zip(figure.axes, (1, 1, 2), strict=False):
        joined = [line for line in ax.lines if line.get_linestyle() == "-"]
        hollow = [line for line in ax.lines if line.get_linestyle() == "None"]
        assert len(joined) == len(hollow) == count
        for line in joined:
            assert [at for at, y in enumerate(line.get_ydata()) if math.isnan(y)] == [2]
        for line in hollow:
            assert [at for at, y in enumerate(line.get_ydata()) if not math.isnan(y)] == [2]
            assert line.get_markerfacecolor() != line.get_color()


def test_the_stated_errors_are_those_of_the_pooled_mapping_with_corrected_intervals() -> None:
    def stated(row):
        if row.bin == 0:
            return FEW
        return ABOVE if row.mapping == "pooled" else WITHIN

    panels = stated_errors(made_up(stated=stated)).axes
    bars = [bar for ax in panels for bar in ax.containers]
    assert len(panels) == 16 and len(bars) == 26
    for bar in bars:
        points, _, (spans,) = bar.lines
        # The bin with too few leagues has no point.
        assert list(points.get_ydata()) == [0.3] * 6
        assert [tuple(x[1] for x in span) for span in spans.get_segments()] == [
            (pytest.approx(0.2), pytest.approx(0.4))
        ] * 6


def test_a_figure_without_any_interval_is_still_drawn() -> None:
    assert len(stated_errors(made_up(stated=lambda row: FEW)).axes) == 16
