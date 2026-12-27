# SPDX-License-Identifier: AGPL-3.0-or-later
import re
from pathlib import Path

import pytest
from small_study import OPEN, made_up, small_study

from open_evaluation.simulations.study_figures import draw_study_figures, repeats, weights
from open_evaluation.simulations.study_report import markdown


def test_the_figures_are_those_that_the_report_shows(tmp_path: Path) -> None:
    results = small_study()
    drawn = draw_study_figures(results, tmp_path)
    shown = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", markdown(results))
    assert drawn == shown
    assert {path.name for path in tmp_path.iterdir()} == set(drawn)
    for path in tmp_path.iterdir():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_a_figure_never_replaces_a_file(tmp_path: Path) -> None:
    (tmp_path / "weights-v1.png").write_text("mine")
    with pytest.raises(FileExistsError):
        draw_study_figures(small_study(), tmp_path)
    assert (tmp_path / "weights-v1.png").read_text() == "mine"


def test_a_weight_figure_has_a_panel_for_each_world_with_every_weight() -> None:
    figure = weights(made_up(lambda *_: OPEN), "v1")
    panels = [ax for ax in figure.axes if ax.get_visible()]
    assert len(panels) == 14
    for ax in panels:
        own, controls = (bars.lines[0] for bars in ax.containers)
        assert list(own.get_xdata()) == [0.1, 0.2, 0.3, 0.5, 0.6, 0.75, 0.9, 1.0]
        assert set(own.get_ydata()) == {OPEN.estimate}
        assert len(controls.get_xdata()) == 3


@pytest.mark.parametrize(("inside", "panels"), [(True, 20), (False, 16)])
def test_a_repeat_figure_has_a_panel_for_each_world_with_every_setting(
    inside: bool, panels: int
) -> None:
    figure = repeats(made_up(lambda *_: OPEN), inside=inside)
    shown = [ax for ax in figure.axes if ax.get_visible()]
    assert len(shown) == panels
    for ax in shown:
        assert len(ax.containers) == 2
        assert all(len(bars.lines[0].get_ydata()) == 13 for bars in ax.containers)
