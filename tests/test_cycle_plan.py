# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import re
from pathlib import Path

import pytest

from open_evaluation.cycle_plan import (
    STANDARD_REASONS,
    CyclePlanError,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
    cycle_label,
    parse_cycle_plan,
    standard_plan,
)

METHOD = Path(__file__).parent.parent / "METHOD.md"
RELEASE = {
    "engine_version": "1.0.0",
    "wheel_sha256": "4" * 64,
    "parameter_set": "v1",
    "parameter_fingerprint": "f" * 16,
}
ENGINE = {
    "kind": "engine",
    "source": "v1.1.0",
    "engine_version": "1.1.0",
    "wheel_sha256": "5" * 64,
    "parameter_set": "v1",
    "parameters": None,
    "parameter_fingerprint": "e" * 16,
    "built_on": RELEASE,
}
PARAMETERS = {
    "kind": "parameters",
    "parameter_set": "v1",
    "parameters": {"k_min": 0.05},
    "parameter_fingerprint": "d" * 16,
    "built_on": RELEASE,
}
IN_REPOSITORY = {
    "kind": "in_repository",
    "name": "weaker-partner",
    "setting": {"w": 0.4},
    "package_version": "0.1.0",
    "package_sha256": "6" * 64,
    "built_on": RELEASE,
}
FITTED = {"name": "w", "value": 0.4, "data_version": "0123456789ab", "cutoff": "2027-02-22"}
NO_CANDIDATE = {
    "cycle": 2,
    "rule": "none",
    "candidate": None,
    "fitted_value": None,
    "standard_plan": False,
    "standard_plan_reason": None,
    "reason": None,
}
FEATURE = NO_CANDIDATE | {"rule": "feature", "candidate": ENGINE, "reason": "Fixes a score."}
NEW_SET = NO_CANDIDATE | {"rule": "parameter-set", "candidate": PARAMETERS}


def data_of(plan: dict[str, object]) -> bytes:
    return json.dumps(plan).encode()


def test_the_label_has_at_least_two_digits() -> None:
    assert [cycle_label(cycle) for cycle in (1, 12, 100)] == ["01", "12", "100"]


@pytest.mark.parametrize(("number", "reason"), list(enumerate(STANDARD_REASONS)))
def test_the_standard_plan_is_the_one_in_the_method(number: int, reason: str) -> None:
    appendix = METHOD.read_text().split("\n## Appendix A.")[1]
    quoted = [line[1:].removeprefix(" ") for line in appendix.splitlines() if line.startswith(">")]
    choices = re.search(r"\[(no plan [^]]*)\]", "\n".join(quoted))
    text = "\n".join(quoted).replace(choices[0], choices[1].split(" | ")[number])
    example = appendix.split("```json\n")[1].split("```")[0]
    plan, cycle_json = standard_plan(7, reason)
    assert plan == text.replace("Cycle NN:", "Cycle 07:") + "\n"
    assert cycle_json == example.replace('"cycle": 1', '"cycle": 7').replace(
        "no_plan_merged", reason
    )


def test_the_standard_plan_can_be_read_back() -> None:
    found = parse_cycle_plan(standard_plan(3, "stale_plan")[1].encode(), 3)
    assert (found.cycle, found.rule, found.candidate) == (3, "none", None)
    assert (found.standard_plan, found.standard_plan_reason) == (True, "stale_plan")


@pytest.mark.parametrize(
    ("plan", "kind"),
    [
        (NO_CANDIDATE, type(None)),
        (FEATURE, EngineCandidate),
        (NEW_SET, ParametersCandidate),
        (NEW_SET | {"candidate": ENGINE | {"parameter_set": "v2"}}, EngineCandidate),
        (NEW_SET | {"candidate": ENGINE | {"parameters": {"k_min": 0.05}}}, EngineCandidate),
        (NEW_SET | {"candidate": PARAMETERS | {"parameters": None}}, ParametersCandidate),
        (FEATURE | {"candidate": IN_REPOSITORY, "fitted_value": FITTED}, InRepositoryCandidate),
    ],
)
def test_valid_plans_are_read(plan: dict[str, object], kind: type) -> None:
    found = parse_cycle_plan(data_of(plan), 2)
    assert type(found.candidate) is kind
    assert found.rule == plan["rule"]
    assert found.reason == plan["reason"]


@pytest.mark.parametrize(
    ("plan", "reason"),
    [
        (NO_CANDIDATE | {"cycle": 3}, "cycle must be 2"),
        (NO_CANDIDATE | {"rule": "defaults"}, "rule must be one of"),
        (NO_CANDIDATE | {"note": "x"}, "exactly these fields"),
        ({k: v for k, v in NO_CANDIDATE.items() if k != "reason"}, "exactly these fields"),
        (NO_CANDIDATE | {"candidate": ENGINE}, "candidate must be null exactly when"),
        (FEATURE | {"candidate": None}, "candidate must be null exactly when"),
        (NO_CANDIDATE | {"fitted_value": FITTED}, "fitted_value must be null"),
        (NO_CANDIDATE | {"standard_plan_reason": "stale_plan"}, "standard_plan_reason"),
        (FEATURE | {"reason": None}, "reason must"),
        (FEATURE | {"reason": "  "}, "reason must"),
        (FEATURE | {"candidate": PARAMETERS}, "rule must be parameter-set"),
        (FEATURE | {"candidate": ENGINE | {"parameters": {"k_min": 0.05}}}, "rule must be param"),
        (FEATURE | {"candidate": ENGINE | {"parameter_set": "v2"}}, "rule must be parameter-set"),
        (NEW_SET | {"candidate": PARAMETERS | {"parameters": {}}}, "candidate.parameters"),
        (FEATURE | {"candidate": ENGINE | {"wheel_sha256": "5"}}, "candidate.wheel_sha256"),
        (FEATURE | {"candidate": ENGINE | {"source": " "}}, "candidate.source"),
        (
            FEATURE | {"candidate": ENGINE | {"parameter_fingerprint": "E" * 16}},
            "candidate.parameter_fingerprint",
        ),
        (
            FEATURE | {"candidate": ENGINE | {"built_on": RELEASE | {"wheel_sha256": "x"}}},
            "candidate.built_on.wheel_sha256",
        ),
        (FEATURE | {"candidate": IN_REPOSITORY | {"setting": {}}}, "candidate.setting"),
        (FEATURE | {"candidate": IN_REPOSITORY | {"package_sha256": ""}}, "package_sha256"),
        (
            FEATURE | {"candidate": IN_REPOSITORY, "fitted_value": FITTED | {"data_version": "1"}},
            "fitted_value.data_version",
        ),
    ],
)
def test_other_plans_are_refused(plan: dict[str, object], reason: str) -> None:
    with pytest.raises(CyclePlanError, match=reason):
        parse_cycle_plan(data_of(plan), 2)


@pytest.mark.parametrize(
    "change",
    [
        {"rule": "feature"},
        {"standard_plan_reason": None},
        {"standard_plan_reason": "other"},
        {"reason": None},
    ],
)
def test_a_standard_plan_has_its_own_six_fields_only(change: dict[str, object]) -> None:
    plan = json.loads(standard_plan(2, "no_plan_merged")[1])
    with pytest.raises(CyclePlanError):
        parse_cycle_plan(data_of(plan | change), 2)


def test_the_example_in_the_readme_is_valid() -> None:
    text = (METHOD.parent / "cycles/README.md").read_text()
    example = text.split("```json\n")[1].split("```")[0]
    assert parse_cycle_plan(example.encode(), 2).rule == "parameter-set"
