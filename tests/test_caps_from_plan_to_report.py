# SPDX-License-Identifier: AGPL-3.0-or-later
"""The real check of the change caps, from the plan through the lock and the score to the report.

The two other parts of a candidate's report are invented, because this package cannot make them.
"""

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest

from conftest import git
from few_matches import make_parts, part
from lock_repo import Place
from new_settings import candidate_with, same_ratings, wheel_with
from open_evaluation import engine_caps
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.candidate_caps import build_change_caps
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.criteria import APPROVED_MOVES, BROKE_CAPS, NO_CAPS, WITHIN_CAPS
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.engine_caps import Cap
from open_evaluation.release import Release, read_release
from open_evaluation.standin import generate
from score_repo import ScorePlace, build_scoring, published
from test_approved_move_texts import move_release
from test_candidate import changed_fingerprint
from test_check_cycles import plan_files, problems
from test_lock import in_repository
from test_score_candidate import plan

__all__ = ["problems"]  # a fixture

CHANGE = {"default_rating": 3.1, "k_min": 0.23}
MOVE = {"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": "Two sources agree."}
SENTENCES = (WITHIN_CAPS, APPROVED_MOVES, BROKE_CAPS, NO_CAPS)
HEADER = "| Setting | Cap | Move | Approved exception | Reason in the plan |"
DEVIATION = "cycles/01/deviation-1"


@pytest.fixture(autouse=True)
def real_part(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    make_parts(monkeypatch)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)


@pytest.fixture
def release(lock_template: Place) -> Release:
    return read_release(lock_template.repo / "release.json")


type FromPlan = Callable[..., ScorePlace]


@pytest.fixture
def from_plan(
    place: Place, lock_template: Place, tmp_path: Path, problems: Callable[..., list[str]]
) -> FromPlan:
    """Check the plan as its pull request does, and lock it."""

    def go(candidate: object, *moves: object, wheel: Path | None = None) -> ScorePlace:
        fields = plan("parameter-set", candidate)
        if moves:
            fields["approved_moves"] = list(moves)
        assert problems(plan_files(place, **fields)) == []
        return build_scoring(lock_template, tmp_path / "cycle", fields, wheel)

    return go


def other_values(release: Release, **changes: object) -> dict[str, object]:
    fingerprint = changed_fingerprint(changes)
    return asdict(
        ParametersCandidate("parameters", release.parameter_set, changes, fingerprint, release)
    )


def check_result(place: ScorePlace, passed: bool, sentence: str, **options: object) -> str:
    """Score, and return the part on the change caps once the report says this of them."""
    text = place.report(place.score(**options).commit)
    [caps] = [one for one in place.public_record().criteria if one.name == "change_caps"]
    assert caps.passed is passed
    assert [one for one in SENTENCES if one in text] == [sentence]
    return part(text, "Change caps")


def test_an_approved_move_reaches_the_report(from_plan: FromPlan, release: Release) -> None:
    shown = check_result(from_plan(other_values(release, **CHANGE), MOVE), True, APPROVED_MOVES)
    assert "the change caps of engine 1.2.0, the release in the lock" in shown
    assert "| `k_min` | 20% of the current value | 0.24604316546762586 to 0.23 |" in shown
    assert HEADER in shown
    row = "| `default_rating` | no move | 3.0 to 3.1 | yes, 3.0 to 3.1 | Two sources agree. |"
    assert row in shown


def test_a_move_past_its_approval_breaks_the_caps(from_plan: FromPlan, release: Release) -> None:
    place = from_plan(other_values(release, **CHANGE), MOVE | {"to": 3.05})
    shown = check_result(place, False, BROKE_CAPS)
    assert "| 3.0 to 3.1 | no, the plan approves only 3.0 to 3.05 |" in shown


def test_a_move_that_nobody_approved_breaks_the_caps(from_plan: FromPlan, release: Release) -> None:
    shown = check_result(from_plan(other_values(release, **CHANGE)), False, BROKE_CAPS)
    assert "| 3.0 to 3.1 | no | none |" in shown


def test_a_candidate_within_its_caps_passes(from_plan: FromPlan, release: Release) -> None:
    shown = check_result(from_plan(other_values(release, k_min=0.23)), True, WITHIN_CAPS)
    assert HEADER not in shown


@pytest.mark.parametrize(
    ("to", "passed", "sentence"), [(0.4, True, APPROVED_MOVES), (0.3, False, BROKE_CAPS)]
)
def test_a_new_setting_of_an_engine_of_its_own(
    to: float,
    passed: bool,
    sentence: str,
    from_plan: FromPlan,
    release: Release,
    tmp_path: Path,
) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", team_weight=0.4)
    candidate = asdict(candidate_with(wheel, release, team_weight=0.4))
    move = {"setting": "team_weight", "from": None, "to": to, "reason": "It is new."}
    place = from_plan(candidate, move, wheel=wheel)
    options = {"candidate_wheel": wheel, "index": published(wheel)}
    shown = check_result(place, passed, sentence, **options)
    assert "| `team_weight` | none for a new setting | null to 0.4 |" in shown


def test_a_new_setting_of_code_in_this_repository(
    from_plan: FromPlan, place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, {"w": 0.5}, True))
    move = {"setting": "w", "from": 0.5, "to": 0.4, "reason": "It is new."}
    shown = check_result(from_plan(in_repository(place), move), True, APPROVED_MOVES)
    assert "| `w` | none for a new setting | 0.5 to 0.4 | yes, 0.5 to 0.4 | It is new. |" in shown


@pytest.mark.parametrize("copied", [True, False])
def test_a_deviation_on_a_newer_release_uses_the_caps_of_the_lock(
    copied: bool, from_plan: FromPlan, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The caps of the newer release would allow this move. They need not be known either."""
    place = from_plan(other_values(release, default_rating=3.1))
    place.fail_locked()
    loose = {name: Cap("absolute", 1.0) for name in engine_caps.CAPS_BY_RELEASE["1.2.0"]}
    newer = dict(engine_caps.CAPS_BY_RELEASE) | ({"9.0.0": loose} if copied else {})
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", newer)
    built_on = move_release(place, monkeypatch)
    path = place.repo / "cycles/01/cycle.json"
    fields = json.loads(path.read_text())
    fields["candidate"]["built_on"] = built_on
    path.write_text(json.dumps(fields))
    git(place.repo, "commit", "-qam", "Build the candidate on the newer release")
    text = place.report(place.score(deviation="A newer release.").commit, folder=DEVIATION)
    assert "Result of the change-cap check: broken." in text
    shown = part(text, "Change caps")
    assert "the change caps of engine 1.2.0, the release in the lock" in shown
    assert "| `default_rating` | no move | 3.0 to 3.1 | no | none |" in shown


def test_a_newer_release_on_main_changes_no_caps(
    from_plan: FromPlan, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    place = from_plan(other_values(release, k_min=0.23))
    newer = json.loads((place.repo / "release.json").read_text()) | {"engine_version": "9.0.0"}
    place.merge({"release.json": json.dumps(newer, indent=2) + "\n"}, pull=False)
    strict = dict(engine_caps.CAPS_BY_RELEASE) | {"9.0.0": {}}
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", strict)
    shown = check_result(place, True, WITHIN_CAPS)
    assert "the change caps of engine 1.2.0, the release in the lock" in shown
