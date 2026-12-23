# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md section 9 ties the rule to whether a candidate changes a parameter value."""

import json
from dataclasses import asdict

import pytest

from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import OpenEvalError
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.check_cycles import check_cycles
from open_evaluation.cycle_plan import CyclePlanError, parse_cycle_plan
from open_evaluation.predict import predict
from open_evaluation.release import read_release
from open_evaluation.source import running_package
from open_evaluation.standin import generate

SAME, OTHER = "a" * 16, "b" * 16
BUILT_ON = {
    "engine_version": "1.0.0",
    "wheel_sha256": "4" * 64,
    "parameter_set": "v1",
    "parameter_fingerprint": SAME,
}


def plan_data(rule: str, candidate: dict[str, object]) -> bytes:
    plan = {
        "cycle": 1,
        "rule": rule,
        "candidate": candidate,
        "fitted_value": None,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": "Why.",
    }
    return json.dumps(plan).encode()


def engine(fingerprint: str, **changes: object) -> dict[str, object]:
    return {
        "kind": "engine",
        "source": "v1.1.0",
        "engine_version": "1.1.0",
        "wheel_sha256": "5" * 64,
        "parameter_set": "v1",
        "parameters": None,
        "parameter_fingerprint": fingerprint,
        "built_on": BUILT_ON,
    } | changes


def test_an_engine_with_another_fingerprint_needs_the_parameter_set_rule() -> None:
    with pytest.raises(CyclePlanError, match="rule must be parameter-set"):
        parse_cycle_plan(plan_data("feature", engine(OTHER)), 1)
    assert parse_cycle_plan(plan_data("parameter-set", engine(OTHER)), 1).rule == "parameter-set"


@pytest.mark.parametrize("name", ["v1", "v2"])
def test_an_engine_with_the_same_fingerprint_uses_the_feature_rule(name: str) -> None:
    candidate = engine(SAME, parameter_set=name)
    assert parse_cycle_plan(plan_data("feature", candidate), 1).rule == "feature"
    with pytest.raises(CyclePlanError, match="rule must be feature"):
        parse_cycle_plan(plan_data("parameter-set", candidate), 1)


def test_changed_parameters_must_change_something() -> None:
    candidate = {
        "kind": "parameters",
        "parameter_set": "v1",
        "parameters": {"default_rating": 3.5},
        "parameter_fingerprint": SAME,
        "built_on": BUILT_ON,
    }
    with pytest.raises(CyclePlanError, match="changes no parameter value"):
        parse_cycle_plan(plan_data("parameter-set", candidate), 1)


@pytest.mark.parametrize(
    ("changes_parameter", "rule", "needed"),
    [
        (True, "feature", "parameter-set"),
        (False, "parameter-set", "feature"),
        (True, "parameter-set", None),
        (False, "feature", None),
    ],
)
def test_code_in_this_repository_says_whether_its_setting_is_a_parameter(
    changes_parameter: bool,
    rule: str,
    needed: str | None,
    place: Place,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = InRepository(
        predict=lambda ledger, cfg, setting: predict(ledger, cfg),
        no_change={"w": 0.5},
        changes_parameter=changes_parameter,
    )
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])
    package = running_package()
    candidate = {
        "kind": "in_repository",
        "name": "test",
        "setting": {"w": 0.4},
        "package_version": package.version,
        "package_sha256": package.sha256,
        "built_on": asdict(read_release(place.repo / "release.json")),
    }
    place.merge(
        {
            "cycles/01/plan.md": "Our plan.\n",
            "cycles/01/cycle.json": plan_data(rule, candidate).decode(),
        }
    )
    clock = FakeClock(at(FIRST_LOCK))
    if needed is None:
        assert check_cycles(place.repo, "origin/main") == []
        assert place.lock(clock=clock).record.rule == rule
        return
    [problem] = check_cycles(place.repo, "origin/main")
    assert f"rule must be {needed}" in problem
    before = place.state()
    with pytest.raises(OpenEvalError, match=f"rule must be {needed}"):
        place.lock(clock=clock)
    assert place.state() == before


def test_the_registry_cannot_leave_that_out() -> None:
    with pytest.raises(TypeError, match="changes_parameter"):
        InRepository(predict=lambda ledger, cfg, setting: [], no_change={"w": 0.5})
