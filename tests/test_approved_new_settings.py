# SPDX-License-Identifier: AGPL-3.0-or-later
"""Approved moves of a setting that the locked release does not have, at the plan and the lock."""

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import with_plan
from lock_repo import Place
from new_settings import candidate_with, same_ratings, wheel_with
from open_evaluation.candidate import IN_REPOSITORY, CandidateError, InRepository
from open_evaluation.lock import LockError
from open_evaluation.release import read_release
from open_evaluation.standin import generate
from test_check_cycles import plan_files, problems
from test_lock import in_repository

__all__ = ["problems"]  # a fixture

type Problems = Callable[..., list[str]]
NEW = {"setting": "team_weight", "from": None, "to": 0.4, "reason": "The candidate adds it."}
OWN = {"setting": "w", "from": 0.5, "to": 0.4, "reason": "The candidate adds it."}


@pytest.fixture
def wheel(tmp_path: Path) -> Path:
    return wheel_with(tmp_path / "engine.whl", team_weight=0.4)


@pytest.fixture
def with_engine(place: Place, wheel: Path) -> Callable[..., dict[str, object]]:
    release = read_release(place.repo / "release.json")
    candidate = asdict(candidate_with(wheel, release, team_weight=0.4))

    def fields(*moves: object) -> dict[str, object]:
        return {"rule": "parameter-set", "candidate": candidate, "approved_moves": list(moves)}

    return fields


def test_a_new_setting_of_an_engine_is_approved_from_null(
    place: Place, wheel: Path, with_engine: Callable[..., dict[str, object]], problems: Problems
) -> None:
    fields = with_engine(NEW)
    assert problems(plan_files(place, **fields)) == []
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    assert place.lock(1, candidate_wheel=wheel).record.rule == "parameter-set"


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        # What is new has no value yet, whatever value the candidate thinks it had.
        ({"from": 0.5}, "has no setting team_weight, so from must be null"),
        ({"from": 0, "to": 1}, "has no setting team_weight, so from must be null"),
        ({"setting": "team_weight[a]", "from": 0.5}, "no single value team_weight.a."),
        # What the release has starts at its value there.
        ({"setting": "k_min"}, "k_min is 0.24604316546762586 in the locked release"),
        ({"setting": "match_weights"}, "no single value match_weights"),
        ({"setting": "version", "to": "2"}, "no single value version"),
        ({"setting": "params_version", "to": "v2"}, "no single value params_version"),
    ],
)
def test_other_starts_are_refused(
    changes: dict[str, object],
    words: str,
    place: Place,
    wheel: Path,
    with_engine: Callable[..., dict[str, object]],
    problems: Problems,
) -> None:
    fields = with_engine(NEW | changes)
    [found] = problems(plan_files(place, **fields))
    assert words.replace(".a.", "[a]") in found
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    before = place.state()
    with pytest.raises(LockError, match=words):
        place.lock(1, candidate_wheel=wheel)
    assert place.state() == before


def test_a_typing_error_in_the_name_is_found_where_the_wheel_is(
    place: Place, wheel: Path, with_engine: Callable[..., dict[str, object]], problems: Problems
) -> None:
    fields = with_engine(NEW | {"setting": "team_wieght"})
    # The pull request does not have the wheel, so it cannot see this.
    assert problems(plan_files(place, **fields)) == []
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    before = place.state()
    with pytest.raises(LockError, match="cycle.json: approved_moves: .*has a setting team_wieght"):
        place.lock(1, candidate_wheel=wheel)
    assert place.state() == before


def test_a_setting_that_only_the_release_has_is_no_typing_error(
    place: Place, tmp_path: Path
) -> None:
    """It is null in the release, and the candidate's engine does not have it any more."""
    gone, release = "max_singles_rating_gap", read_release(place.repo / "release.json")
    wheel = wheel_with(tmp_path / "other.whl", gone)
    move = {"setting": gone, "from": None, "to": 1, "reason": "Just in case."}
    candidate = asdict(candidate_with(wheel, release, gone))
    with_plan(place, 1, rule="parameter-set", candidate=candidate, approved_moves=[move])
    assert place.lock(1, candidate_wheel=wheel).record.rule == "parameter-set"


def test_an_engine_whose_settings_cannot_be_read_does_not_lock(
    place: Place, tmp_path: Path
) -> None:
    """The score needs them for the check of the caps, and nothing can be changed by then."""
    then = "Config.to_dict = lambda self: [1]"
    broken = wheel_with(tmp_path / "broken.whl", team_weight=0.4, then=then)
    release = read_release(place.repo / "release.json")
    planned = asdict(candidate_with(broken, release, team_weight=0.4))
    with_plan(place, 1, rule="parameter-set", candidate=planned)
    before = place.state()
    with pytest.raises(CandidateError, match="other than its settings"):
        place.lock(1, candidate_wheel=broken)
    assert place.state() == before


# Code in this repository.


@pytest.fixture
def code(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = InRepository(same_ratings, {"w": 0.5, "k_min": 0.1}, True)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])


@pytest.mark.usefixtures("code")
def test_a_new_setting_of_code_here_starts_where_it_repeats_the_release(
    place: Place, problems: Problems
) -> None:
    fields = {"rule": "parameter-set", "candidate": in_repository(place), "approved_moves": [OWN]}
    assert problems(plan_files(place, **fields)) == []
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    assert place.lock(1).record.rule == "parameter-set"


@pytest.mark.usefixtures("code")
@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"from": 0.45}, "w is 0.5 where the candidate repeats the locked release"),
        ({"from": None}, "w is 0.5 where the candidate repeats the locked release"),
        ({"setting": "v"}, "no single value v"),
        ({"setting": "v", "from": None}, "no single value v"),
        ({"setting": "k_max", "from": 0.5}, "k_max is 1.2302158273381294"),
        (
            {"setting": "k_min", "from": 0.24604316546762586},
            "k_min is 0.1 where the candidate repeats the locked release",
        ),
    ],
)
def test_other_starts_of_code_here_are_refused(
    changes: dict[str, object], words: str, place: Place, problems: Problems
) -> None:
    moves = [OWN | changes]
    fields = {"rule": "parameter-set", "candidate": in_repository(place), "approved_moves": moves}
    [found] = problems(plan_files(place, **fields))
    assert words in found
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    before = place.state()
    with pytest.raises(LockError, match=words):
        place.lock(1)
    assert place.state() == before
