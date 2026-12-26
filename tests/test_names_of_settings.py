# SPDX-License-Identifier: AGPL-3.0-or-later
"""Names and texts of a candidate's settings that its report could not show.

They reach the report from the candidate's own engine or code. After the lock nobody can change
them any more, and every score of the cycle would fail.
"""

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from conftest import git, match_id
from cycle_ends import with_plan
from lock_repo import TERM, Place
from new_settings import candidate_with, same_ratings, settings_of, wheel_with
from open_evaluation import OpenEvalError
from open_evaluation.candidate import IN_REPOSITORY, CandidateError, InRepository
from open_evaluation.publish import IdentifierError
from open_evaluation.release import read_release
from open_evaluation.standin import generate
from open_evaluation.terms import ForbiddenTermError
from score_data import CFG
from test_check_cycles import plan_files, problems
from test_lock import in_repository

__all__ = ["problems"]  # a fixture

TERM_NAME = TERM.replace(" ", "_")
CODE_NAME = "p_7k3m_9x2q"
CODE = "M-ABCD-0000-0101"
KNOWN = match_id(1)  # in the export of the lock


@pytest.fixture(autouse=True)
def few_matches_for_parity(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])


def check_refused(place: Place, error: type[OpenEvalError], *hidden: str, **options: Any) -> None:
    before = place.state()
    with pytest.raises(error) as caught:
        place.lock(1, **options)
    for text in hidden:
        assert text not in str(caught.value)
    assert place.state() == before


@pytest.mark.parametrize(
    ("changes", "error", "hidden"),
    [
        # The name, whether the setting has a value or not.
        ({f"{TERM_NAME}_weight": None}, ForbiddenTermError, TERM_NAME),
        ({f"{TERM_NAME}_weight": 0.4}, ForbiddenTermError, TERM_NAME),
        ({CODE_NAME: None}, IdentifierError, CODE_NAME),
        ({CODE_NAME: 0.4}, IdentifierError, CODE_NAME),
        # A text, wherever it is.
        ({"new_mode": TERM}, ForbiddenTermError, TERM),
        ({"new_mode": CODE}, IdentifierError, CODE),
        ({"new_mode": KNOWN}, IdentifierError, KNOWN),
        ({"new_modes": [["a", TERM]]}, ForbiddenTermError, TERM),
        ({"new_modes": TERM.split()}, ForbiddenTermError, TERM.split()[0]),
        ({"new_weights": {"a": TERM}}, ForbiddenTermError, TERM),
        ({"new_weights": {TERM_NAME: 0.4}}, ForbiddenTermError, TERM_NAME),
        ({"new_weights": {"a": [{TERM_NAME: 0.4}]}}, ForbiddenTermError, TERM_NAME),
        # Of a setting that the release has.
        ({"allowed_game_formats": [[TERM, 11]]}, ForbiddenTermError, TERM),
        ({"match_weights": {TERM_NAME: 0.4}}, ForbiddenTermError, TERM_NAME),
        ({"win_weight": CODE}, IdentifierError, CODE),
        # A report cannot have these in the name of a setting.
        ({"new`weight": None}, CandidateError, "new`weight"),
        ({"new|weight": 0.4}, CandidateError, "new|weight"),
        ({"new\nweight": 0.4}, CandidateError, "new\nweight"),
        ({"new\ud800weight": 0.4}, CandidateError, "weight"),
        ({"": 0.4}, CandidateError, "''"),
    ],
)
def test_an_engine_whose_settings_no_report_could_show_does_not_lock(
    changes: dict[str, Any],
    error: type[OpenEvalError],
    hidden: str,
    place: Place,
    tmp_path: Path,
) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", **changes)
    candidate = asdict(candidate_with(wheel, read_release(place.repo / "release.json"), **changes))
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    check_refused(place, error, hidden, candidate_wheel=wheel)


@pytest.mark.parametrize(
    ("no_change", "setting", "error", "hidden"),
    [
        ({"mode": "a"}, {"mode": TERM}, ForbiddenTermError, TERM),
        ({"mode": TERM}, {"mode": "a"}, ForbiddenTermError, TERM),
        ({TERM_NAME: 1}, {TERM_NAME: 2}, ForbiddenTermError, TERM_NAME),
        ({TERM_NAME: 1, "w": 1}, {"w": 2}, ForbiddenTermError, TERM_NAME),
        ({"w": {CODE: 1}}, {"w": {CODE: 2}}, IdentifierError, CODE),
        ({"w`": 1}, {"w`": 2}, CandidateError, "w`"),
        ({"w": {"a|b": 1}}, {"w": {"a|b": 2}}, CandidateError, "a|b"),
    ],
)
def test_code_here_whose_settings_no_report_could_show_does_not_lock(
    no_change: dict[str, Any],
    setting: dict[str, Any],
    error: type[OpenEvalError],
    hidden: str,
    place: Place,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, no_change, True))
    with_plan(place, 1, rule="parameter-set", candidate=in_repository(place, setting=setting))
    check_refused(place, error, hidden)


def test_the_name_in_an_approved_move_is_no_code(
    place: Place, tmp_path: Path, problems: Callable[..., list[str]]
) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", team_weight=0.4)
    release = read_release(place.repo / "release.json")
    fields = {
        "rule": "parameter-set",
        "candidate": asdict(candidate_with(wheel, release, team_weight=0.4)),
        "approved_moves": [{"setting": CODE_NAME, "from": None, "to": 0.4, "reason": "It is new."}],
    }
    [found] = problems(plan_files(place, **fields))
    assert "approved_moves.0.setting holds text in the form of a code" in found
    assert CODE_NAME not in found
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    check_refused(place, IdentifierError, CODE_NAME, candidate_wheel=wheel)


def test_a_forbidden_term_in_the_name_of_an_approved_move_stops_the_lock(
    place: Place, tmp_path: Path
) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", team_weight=0.4)
    release = read_release(place.repo / "release.json")
    candidate = asdict(candidate_with(wheel, release, team_weight=0.4))
    move = {"setting": TERM_NAME, "from": None, "to": 0.4, "reason": "It is new."}
    with_plan(place, 1, rule="parameter-set", candidate=candidate, approved_moves=[move])
    check_refused(place, ForbiddenTermError, TERM_NAME, candidate_wheel=wheel)


# What a report can show.


def test_ordinary_settings_lock(place: Place, tmp_path: Path) -> None:
    changes = {"team_weight": 0.4, "a_limit": None, "new_mode": "fast", "steps": ["a", 1, True]}
    wheel = wheel_with(tmp_path / "engine.whl", "max_rating", **changes)
    release = read_release(place.repo / "release.json")
    candidate = asdict(candidate_with(wheel, release, "max_rating", **changes))
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    assert place.lock(1, candidate_wheel=wheel).record.rule == "parameter-set"


def test_every_setting_of_the_release_can_be_in_a_report(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The names and texts of the engine itself have no form of a code. All are moved here."""
    settings = settings_of(CFG)
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, settings, True))
    moved = {
        name: {key: 9 for key in value} if name == "match_weights" else None
        for name, value in settings.items()
    }
    candidate = in_repository(place, setting=moved)
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    assert place.lock(1).record.rule == "parameter-set"


def test_a_text_that_the_candidate_did_not_change_is_not_checked(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report names no such setting."""
    entry = InRepository(same_ratings, {"mode": TERM, "w": 0.5}, True)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    candidate = in_repository(place, setting={"mode": TERM, "w": 0.4})
    # The plan itself holds the text, and no lock checks the setting of a candidate for that.
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    assert place.lock(1).record.rule == "parameter-set"
