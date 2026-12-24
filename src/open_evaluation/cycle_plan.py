# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rule of a cycle as cycle.json states it, and the standard plan of METHOD.md, Appendix A.

cycles/README.md describes the file for the people who write one.
"""

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, NoReturn, get_args

from . import OpenEvalError
from .release import Release, same_release
from .typed_json import JsonError, load, read

Rule = Literal["none", "feature", "parameter-set"]
StandardReason = Literal["no_plan_merged", "parity_failed", "stale_plan"]
STANDARD_REASONS: tuple[StandardReason, ...] = get_args(StandardReason)

# How many hexadecimal digits each has.
_SHA256 = 64
_FINGERPRINT = 16
_DATA_VERSION = 12

_PLAN_TEXT = """\
Cycle {label}: standard plan, rule `none`.

This cycle tests no candidate. It reports on the locked release only: the release in \
`release.json` at the lock. It has no fitted value, no expected half-width and no rule outcome \
sentence. Every other result of the method is reported as for any cycle with no candidate \
(section 8, "A cycle with no candidate").

This cycle uses the standard plan because {reason}. This is a reported deviation (section 14).
"""
REASON_TEXTS: dict[StandardReason, str] = {
    "no_plan_merged": "no plan for it was merged by its lock",
    "parity_failed": "its in-repository candidate failed its parity test at the lock",
    "stale_plan": (
        "its merged plan's candidate was built on, or its in-repository parity was shown "
        "against, a release other than the one in `release.json` at its lock"
    ),
}


class CyclePlanError(OpenEvalError):
    """A cycle.json that is not valid."""


@dataclass(frozen=True)
class EngineCandidate:
    """An engine release, tag or commit with its own wheel."""

    kind: Literal["engine"]
    source: str
    engine_version: str
    wheel_sha256: str
    parameter_set: str
    parameters: dict[str, Any] | None
    parameter_fingerprint: str
    built_on: Release

    @property
    def release(self) -> Release:
        """The engine and its settings as a release.json would name them."""
        return Release(
            engine_version=self.engine_version,
            wheel_sha256=self.wheel_sha256,
            parameter_set=self.parameter_set,
            parameter_fingerprint=self.parameter_fingerprint,
        )


@dataclass(frozen=True)
class ParametersCandidate:
    """The locked release with other parameter values."""

    kind: Literal["parameters"]
    parameter_set: str
    parameters: dict[str, Any] | None
    parameter_fingerprint: str
    built_on: Release


@dataclass(frozen=True)
class InRepositoryCandidate:
    """Code in this package, at one setting."""

    kind: Literal["in_repository"]
    name: str
    setting: dict[str, Any]
    package_version: str
    package_sha256: str
    built_on: Release


Candidate = EngineCandidate | ParametersCandidate | InRepositoryCandidate


@dataclass(frozen=True)
class FittedValue:
    """A value that was fitted before the lock, and the export it was fitted on."""

    name: str
    value: float
    data_version: str
    cutoff: date


@dataclass(frozen=True)
class CyclePlan:
    """The content of a cycle.json."""

    cycle: int
    rule: Rule
    candidate: Candidate | None
    fitted_value: FittedValue | None
    standard_plan: bool
    standard_plan_reason: StandardReason | None
    reason: str | None


def cycle_label(cycle: int) -> str:
    """The NN of cycles/NN and of a lock's branch and tag."""
    return f"{cycle:02d}"


def standard_plan(cycle: int, reason: StandardReason) -> tuple[str, str]:
    """The plan.md and cycle.json of Appendix A for this cycle and reason."""
    plan = _PLAN_TEXT.format(label=cycle_label(cycle), reason=REASON_TEXTS[reason])
    fields = {
        "cycle": cycle,
        "rule": "none",
        "candidate": None,
        "fitted_value": None,
        "standard_plan": True,
        "standard_plan_reason": reason,
    }
    return plan, json.dumps(fields, indent=2) + "\n"


def parse_cycle_plan(data: bytes, cycle: int) -> CyclePlan:
    """The plan in the cycle.json of this cycle. Raises CyclePlanError when it is not valid."""
    try:
        found = load(data)
        # Appendix A fixes the standard file in full, so it has no reason field.
        if found.get("standard_plan") is True:
            if "reason" in found:
                _refuse("a standard plan has no field reason")
            found["reason"] = None
        plan = read(CyclePlan, found)
    except JsonError as error:
        raise CyclePlanError(str(error)) from None
    if plan.cycle != cycle:
        _refuse(f"cycle must be {cycle}, the number of its folder")
    if (plan.candidate is None) != (plan.rule == "none"):
        _refuse("candidate must be null exactly when the rule is none")
    if plan.standard_plan != (plan.standard_plan_reason is not None):
        _refuse("standard_plan_reason must be null exactly when standard_plan is false")
    if plan.standard_plan and plan.rule != "none":
        _refuse("rule must be none in a standard plan")
    if plan.rule == "feature" and not (plan.reason or "").strip():
        _refuse("reason must say why the change is made, for the rule feature")
    if plan.fitted_value is not None:
        _check_fitted(plan)
    if plan.candidate is not None:
        _check_candidate(plan.candidate, plan.rule)
    return plan


def check_rule(rule: Rule, changes_a_value: bool) -> None:
    """Raise CyclePlanError unless the rule is the one that METHOD.md section 9 gives."""
    if changes_a_value and rule != "parameter-set":
        _refuse("rule must be parameter-set when the candidate changes a parameter value")
    if not changes_a_value and rule != "feature":
        _refuse("rule must be feature when the candidate changes no parameter value")


def _refuse(reason: str) -> NoReturn:
    raise CyclePlanError(reason)


def _check_hex(field: str, value: str, digits: int) -> None:
    if not re.fullmatch(f"[0-9a-f]{{{digits}}}", value):
        _refuse(f"{field} must be {digits} lowercase hexadecimal digits")


def _check_named(field: str, value: str) -> None:
    if not value.strip():
        _refuse(f"{field} must not be empty")


def _check_fitted(plan: CyclePlan) -> None:
    if plan.candidate is None:
        _refuse("fitted_value must be null when there is no candidate")
    _check_named("fitted_value.name", plan.fitted_value.name)
    _check_hex("fitted_value.data_version", plan.fitted_value.data_version, _DATA_VERSION)


def _check_candidate(candidate: Candidate, rule: Rule) -> None:
    release = candidate.built_on
    _check_named("candidate.built_on.engine_version", release.engine_version)
    _check_named("candidate.built_on.parameter_set", release.parameter_set)
    _check_hex("candidate.built_on.wheel_sha256", release.wheel_sha256, _SHA256)
    _check_hex(
        "candidate.built_on.parameter_fingerprint", release.parameter_fingerprint, _FINGERPRINT
    )
    if isinstance(candidate, InRepositoryCandidate):
        _check_named("candidate.name", candidate.name)
        _check_named("candidate.package_version", candidate.package_version)
        _check_hex("candidate.package_sha256", candidate.package_sha256, _SHA256)
        if not candidate.setting:
            _refuse("candidate.setting must hold at least one value")
        return
    _check_named("candidate.parameter_set", candidate.parameter_set)
    _check_hex("candidate.parameter_fingerprint", candidate.parameter_fingerprint, _FINGERPRINT)
    if candidate.parameters == {}:
        _refuse("candidate.parameters must be null when no setting differs from the set")
    if isinstance(candidate, EngineCandidate):
        _check_named("candidate.source", candidate.source)
        _check_named("candidate.engine_version", candidate.engine_version)
        _check_hex("candidate.wheel_sha256", candidate.wheel_sha256, _SHA256)
    # The fingerprint also changes when the engine renames or removes a setting.
    changes_a_value = candidate.parameter_fingerprint != release.parameter_fingerprint
    if isinstance(candidate, ParametersCandidate) and not changes_a_value:
        _refuse("the candidate changes no parameter value, so there is nothing to test")
    if isinstance(candidate, EngineCandidate) and same_release(candidate.release, release):
        _refuse("the candidate is the release that it was built on, so there is nothing to test")
    check_rule(rule, changes_a_value)
