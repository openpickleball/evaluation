# SPDX-License-Identifier: AGPL-3.0-or-later
"""A release whose change caps this package has no copy of: an error, and never "none"."""

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import with_plan
from few_matches import make_parts
from lock_repo import Place
from new_settings import same_ratings
from open_evaluation import engine_caps
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.candidate_caps import build_change_caps
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.criteria import NO_CAPS, WITHIN_CAPS
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.lock import LockError
from open_evaluation.release import read_release
from open_evaluation.score_sources import ScoreError
from open_evaluation.standin import generate
from score_repo import ScorePlace, build_scoring
from test_candidate import changed_fingerprint, engine_candidate, make_wheel
from test_check_cycles import plan_files, problems
from test_lock import in_repository
from test_score_candidate import plan

__all__ = ["problems"]  # a fixture

CHANGE = {"k_min": 0.23}
UNKNOWN = "no copy of the change caps of engine 1.2.0"
KINDS = ("parameters", "engine", "in_repository")
type Problems = Callable[..., list[str]]


@pytest.fixture(autouse=True)
def invented_code(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, {"w": 0.5}, True))
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])


def forget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Take the caps of engine 1.2.0 out of this package."""
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", {"1.0.0": None})


def candidate_of(kind: str, place: Place, wheel: Path) -> dict[str, object]:
    release = read_release(place.repo / "release.json")
    changes = {"parameters": CHANGE, "parameter_fingerprint": changed_fingerprint(CHANGE)}
    if kind == "in_repository":
        return in_repository(place)
    if kind == "engine":
        return asdict(engine_candidate(wheel, built_on=release, **changes))
    return asdict(
        ParametersCandidate("parameters", release.parameter_set, **changes, built_on=release)
    )


@pytest.fixture
def wheel(tmp_path: Path) -> Path:
    return make_wheel(tmp_path / "engine.whl")


@pytest.mark.parametrize("kind", KINDS)
def test_the_plan_is_refused(
    kind: str, place: Place, wheel: Path, problems: Problems, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = {"rule": "parameter-set", "candidate": candidate_of(kind, place, wheel)}
    assert problems(plan_files(place, **fields)) == []
    forget(monkeypatch)
    [found] = problems(plan_files(place, **fields))
    assert UNKNOWN in found and "cycles/01/cycle.json" in found


@pytest.mark.parametrize("kind", KINDS)
def test_the_lock_is_refused(
    kind: str, place: Place, wheel: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_plan(place, 1, rule="parameter-set", candidate=candidate_of(kind, place, wheel))
    before = place.state()
    options = {"candidate_wheel": wheel} if kind == "engine" else {}
    with monkeypatch.context() as patch:
        forget(patch)
        with pytest.raises(LockError, match=UNKNOWN):
            place.lock(1, **options)
    assert place.state() == before
    assert place.lock(1, **options).record.rule == "parameter-set"


def test_a_plan_that_needs_no_caps_is_not_refused(
    place: Place, wheel: Path, problems: Problems, monkeypatch: pytest.MonkeyPatch
) -> None:
    forget(monkeypatch)
    release = read_release(place.repo / "release.json")
    feature = asdict(engine_candidate(wheel, built_on=release))
    fields = {"rule": "feature", "reason": "Why.", "candidate": feature}
    assert problems(plan_files(place, **fields)) == []
    # The lock replaces a stale plan, so its caps are not asked for.
    stale = candidate_of("parameters", place, wheel)
    stale["built_on"] = stale["built_on"] | {"engine_version": "0.9.0"}
    fields = {"rule": "parameter-set", "candidate": stale}
    assert problems(plan_files(place, **fields)) == []
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **fields)
    assert place.lock(1).record.standard_plan_reason == "stale_plan"


@pytest.fixture
def scoring_place(lock_template: Place, tmp_path: Path, wheel: Path, no_flush: None) -> ScorePlace:
    fields = plan("parameter-set", candidate_of("parameters", lock_template, wheel))
    return build_scoring(lock_template, tmp_path / "cycle", fields)


def test_the_score_is_refused_before_a_run_is_logged(
    scoring_place: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_parts(monkeypatch)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)
    before = scoring_place.state()
    with monkeypatch.context() as patch:
        forget(patch)
        for options in ({}, {"submitter_check": None}):
            with pytest.raises(ScoreError, match=UNKNOWN):
                scoring_place.score(**options)
        assert scoring_place.state() == before
        assert scoring_place.runs() == {}
    text = scoring_place.report(scoring_place.score().commit)
    assert WITHIN_CAPS in text and NO_CAPS not in text


def test_a_deviation_is_refused_too(
    scoring_place: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_parts(monkeypatch)
    scoring_place.score()
    before = scoring_place.state()
    forget(monkeypatch)
    with pytest.raises(ScoreError, match=UNKNOWN):
        scoring_place.score(deviation="Why.")
    assert scoring_place.state() == before
