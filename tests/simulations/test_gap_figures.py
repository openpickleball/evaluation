# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figure of the study of a rating gap."""

import re
from pathlib import Path

import pytest
from small_gap import Case, Made, but, made_up, small_gap

from open_evaluation.simulations.gap_figures import draw_gap_figures, errors_by_cell
from open_evaluation.simulations.gap_leagues import CELLS
from open_evaluation.simulations.gap_report import markdown


def uneven(case: Case, usual: Made) -> Made | None:
    """Another error in every cell, one that is not precise and one without a result."""
    if case.number == 20:
        return Made(None)
    error = 0.01 * case.number + (0.05 if case.last else 0) + 0.0001 * case.league
    return Made(error, width=0.13 if case.number == 10 else 0.1)


def test_every_cell_has_a_point_for_each_size() -> None:
    figure = errors_by_cell(made_up(but(uneven)))
    (ax,) = figure.axes
    assert [text.get_text() for text in ax.get_yticklabels()] == [cell.name for cell in CELLS]
    points = {
        (line.get_gid(), round(line.get_ydata()[0])): line for line in ax.lines if line.get_gid()
    }
    # The last cell has no result, and so no point.
    assert len(points) == 19 * 2
    for (size, row), line in points.items():
        error = 1.0 * (row + 1) + (5 if size == "7500" else 0) + 0.995
        assert line.get_xdata()[0] == pytest.approx(error, abs=0.01)
        # A cell that is not precise has an empty mark.
        assert (line.get_markerfacecolor() == ax.get_facecolor()) is False
        assert (line.get_fillstyle() == "none") is (row == 9)
    low, high = ax.get_xlim()
    assert low < -2 and high > 25


def test_a_cell_without_a_result_says_so() -> None:
    (ax,) = errors_by_cell(made_up(but(uneven))).axes
    found = [(text.get_text(), round(text.get_position()[1])) for text in ax.texts]
    assert found == [("no result at 2,500", 19), ("no result at 7,500", 19)]
    (ax,) = errors_by_cell(made_up()).axes
    assert not ax.texts


def test_the_sizes_differ_in_more_than_colour() -> None:
    figure = errors_by_cell(made_up())
    (ax,) = figure.axes
    looks = {
        (line.get_gid(), line.get_color(), line.get_marker()) for line in ax.lines if line.get_gid()
    }
    assert len({color for _, color, _ in looks}) == len({mark for *_, mark in looks}) == 2
    (legend,) = figure.legends
    texts = [text.get_text() for text in legend.texts]
    assert texts[:2] == ["2,500 usable matches", "7,500 usable matches"]
    assert len(texts) == 4


def test_the_figure_is_the_one_that_the_report_shows(tmp_path: Path) -> None:
    results = small_gap()
    drawn = draw_gap_figures(results, tmp_path)
    assert drawn == re.findall(r"!\[[^\]]+\]\(([^)]+)\)", markdown(results))
    (path,) = tmp_path.iterdir()
    assert path.name == drawn[0] and path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(FileExistsError):
        draw_gap_figures(results, tmp_path)
