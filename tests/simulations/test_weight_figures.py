# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figure of the study of the team weight."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
from matplotlib.axes import Axes
from small_team_weight import made_up, only_offers, small_team_weight

from open_evaluation.simulations.weight_figures import draw_weight_figures, offered_values
from open_evaluation.simulations.weight_leagues import TRUE_WEIGHTS, WORLDS
from open_evaluation.simulations.weight_report import markdown

NAMES = [world.name for world in WORLDS]
MATCHES = [400, 800, 1600, 3200, 6400]


def curves(ax: Axes) -> dict[str, tuple[list[float], list[float]]]:
    return {
        line.get_label(): (list(line.get_xdata()), list(line.get_ydata()))
        for line in ax.lines
        if not line.get_label().startswith("_")
    }


def flat_lines(ax: Axes) -> list[float]:
    """The heights of the lines that are not of a world."""
    return [line.get_ydata()[0] for line in ax.lines if line.get_label().startswith("_")]


def test_each_true_weight_has_a_panel_with_a_line_for_each_world() -> None:
    results = made_up()
    figure = offered_values(results)
    assert [ax.get_title() for ax in figure.axes] == [
        "True weight 0.50 (own scale, dashed line at 5%)",
        "True weight 0.58",
        "True weight 2/3",
    ]
    seen = set()
    for ax, weight in zip(figure.axes, TRUE_WEIGHTS, strict=True):
        found = curves(ax)
        assert list(found) == NAMES
        for name, (x, y) in found.items():
            assert x == MATCHES
            offers = [
                sum(o.found.offered is not None for o in results.cells[name, weight, size])
                for size in MATCHES
            ]
            assert y == pytest.approx([count / 40 for count in offers])
            seen.add(tuple(offers))
    assert len(seen) > 15


def test_only_the_first_panel_has_the_line_of_the_bar() -> None:
    figure = offered_values(made_up())
    assert [flat_lines(ax) for ax in figure.axes] == [[0.05], [], []]


@pytest.mark.parametrize("always", [True, False])
def test_every_rate_is_inside_its_panel(always: bool) -> None:
    figure = offered_values(only_offers(lambda case: always, leagues=3))
    for ax in figure.axes:
        low, high = ax.get_ylim()
        assert low < float(always) < high
    assert figure.axes[0].get_ylim()[1] > 0.05
    assert figure.axes[1].get_ylim() == figure.axes[2].get_ylim()


def test_no_two_worlds_look_alike() -> None:
    figure = offered_values(made_up())
    for ax in figure.axes:
        lines = [line for line in ax.lines if line.get_label() in NAMES]
        assert len({line.get_color() for line in lines}) == len(NAMES)
        assert len({line.get_marker() for line in lines}) == len(NAMES)
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.texts] == NAMES


def test_a_world_without_a_style_is_an_error_and_never_left_out() -> None:
    results = small_team_weight()
    more = tuple(replace(results.worlds[0], name=str(at)) for at in range(8))
    with pytest.raises(ValueError, match="style"):
        offered_values(replace(results, worlds=more))


def test_the_figure_is_the_one_that_the_report_shows(tmp_path: Path) -> None:
    results = small_team_weight()
    drawn = draw_weight_figures(results, tmp_path)
    assert drawn == re.findall(r"!\[[^\]]+\]\(([^)]+)\)", markdown(results))
    (path,) = tmp_path.iterdir()
    assert path.name == drawn[0] and path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(FileExistsError):
        draw_weight_figures(results, tmp_path)
