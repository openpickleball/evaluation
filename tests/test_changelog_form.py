# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the changelog entry reads once it is shown as Markdown."""

import re

import pytest

from lock_repo import Place
from open_evaluation.changelog import entry, read_public
from score_repo import ScorePlace, build_scoring, published
from shift_cycles import parameters_plan, real_parts, to_report
from test_score_candidate import engine, engine_template, wheel_of

__all__ = ["engine", "engine_template"]  # fixtures


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    real_parts(monkeypatch)


def test_two_lists_do_not_run_into_one(
    lock_template: Place, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Markdown shows two lists with only an empty line between them as a single one."""
    fields = parameters_plan(lock_template, default_rating=3.6)
    place = build_scoring(lock_template, tmp_path_factory.mktemp("cycle"), fields)
    place.score()
    to_report(place)
    assert not re.search(r"^- .*\n\n- ", entry(read_public(place.repo, 1)), re.MULTILINE)


def test_a_feature_that_ships_is_not_called_a_new_set(engine: ScorePlace) -> None:
    wheel = wheel_of(engine)
    engine.score(candidate_wheel=wheel, index=published(wheel))
    to_report(engine)
    top = entry(read_public(engine.repo, 1)).split("### Reason")[0]
    assert "**This candidate ships.**" in top
    assert "names a new set" not in top
    assert "It changes code, and brings no new parameter set." in top
