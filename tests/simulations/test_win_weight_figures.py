# SPDX-License-Identifier: AGPL-3.0-or-later
import re
from pathlib import Path

import pytest
from small_win_weight import made_up, small_win_weight

from open_evaluation.simulations.pool_leagues import Way
from open_evaluation.simulations.win_weight_figures import (
    draw_win_weight_figures,
    gap_by_night,
    thrown_matches,
)
from open_evaluation.simulations.win_weight_report import markdown


def test_the_figures_are_those_that_the_report_shows(tmp_path: Path) -> None:
    results = small_win_weight()
    drawn = draw_win_weight_figures(results, tmp_path)
    assert sorted(drawn) == sorted(re.findall(r"!\[[^\]]+\]\(([^)]+)\)", markdown(results)))
    assert {path.name for path in tmp_path.iterdir()} == set(drawn)
    for path in tmp_path.iterdir():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    with pytest.raises(FileExistsError):
        draw_win_weight_figures(results, tmp_path)


def lines_of(ax) -> dict[str, tuple[list[float], list[float]]]:
    return {
        line.get_label().removesuffix(" (E)"): (list(line.get_xdata()), list(line.get_ydata()))
        for line in ax.lines
        if not line.get_label().startswith("_")
    }


def test_each_way_to_throw_has_a_panel_with_the_curves_of_its_world() -> None:
    results = made_up()
    figure = thrown_matches(results)
    curves = {(r.world, r.setting, r.way): list(r.means) for r in results.curves}
    assert [ax.get_title() for ax in figure.axes] == [str(way) for way in Way]
    for ax, way in zip(figure.axes, Way, strict=True):
        lines = lines_of(ax)
        assert len(lines) == 6
        for name, (x, y) in lines.items():
            assert y == curves["as league", name, way] and x == list(range(1, 61))
        # The upright line stands at the last of 15 thrown matches.
        assert any(set(line.get_xdata()) == {15} for line in ax.lines)


def test_each_factor_has_a_panel_with_the_rule_its_control_and_the_true_matches() -> None:
    results = made_up()
    figure = gap_by_night(results)
    curves = {(r.world, r.setting): list(r.means) for r in results.curves}
    expected = [
        ["present", "bridges x1.5", "elsewhere x1.5"],
        ["present", "bridges x2", "elsewhere x2", "true cross-pool x2"],
        ["present", "bridges x3", "elsewhere x3", "true cross-pool x3"],
    ]
    assert [list(lines_of(ax)) for ax in figure.axes] == expected
    for ax in figure.axes:
        for name, (x, y) in lines_of(ax).items():
            assert y == curves["three a night", name] and x == list(range(21, 41))


@pytest.mark.parametrize("draw", [thrown_matches, gap_by_night])
def test_a_setting_that_needs_an_exception_is_marked(draw) -> None:
    figure = draw(made_up())
    labels = [t.get_text() for ax in figure.axes if ax.get_legend() for t in ax.get_legend().texts]
    for label in labels:
        free = label in ("present", "win_weight 0.10", "K x0.8", "K x1.2")
        assert label.endswith("(E)") != free
    assert "(E): needs an approved exception" in [text.get_text() for text in figure.texts]
