# SPDX-License-Identifier: AGPL-3.0-or-later
"""An engine candidate that is the locked release itself gives nothing to test."""

from collections.abc import Callable
from dataclasses import asdict

import pytest

from lock_repo import Place
from open_evaluation.cycle_plan import CyclePlanError, EngineCandidate, parse_cycle_plan
from open_evaluation.release import read_release
from test_cycle_plan import ENGINE, FEATURE, NEW_SET, NEW_VALUES, RELEASE, data_of
from test_lock import merge_plan, refused  # noqa: F401  (a fixture)

UNCHANGED = ENGINE | {name: RELEASE[name] for name in ("engine_version", "wheel_sha256")}


@pytest.mark.parametrize(
    "candidate",
    [
        UNCHANGED,
        # Neither the name of a set nor of the source changes a prediction.
        UNCHANGED | {"parameter_set": "v2", "source": "main"},
        # A setting that is given and changes nothing.
        UNCHANGED | {"parameters": {"k_min": 0.05}},
    ],
)
def test_the_locked_release_is_no_candidate(candidate: dict[str, object]) -> None:
    with pytest.raises(CyclePlanError, match="nothing to test"):
        parse_cycle_plan(data_of(FEATURE | {"candidate": candidate}), 2)


@pytest.mark.parametrize(
    "plan",
    [
        NEW_SET | {"candidate": UNCHANGED | NEW_VALUES},
        FEATURE | {"candidate": UNCHANGED | {"wheel_sha256": "5" * 64}},
        FEATURE | {"candidate": ENGINE},
    ],
)
def test_an_engine_that_differs_in_one_value_can_be_tested(plan: dict[str, object]) -> None:
    assert isinstance(parse_cycle_plan(data_of(plan), 2).candidate, EngineCandidate)


def test_a_lock_refuses_the_locked_release_as_its_candidate(
    place: Place,
    refused: Callable,  # noqa: F811
) -> None:
    release = asdict(read_release(place.repo / "release.json"))
    candidate = {"kind": "engine", "source": "v1.0.0", "parameters": None, "built_on": release}
    merge_plan(place, rule="feature", reason="Why.", candidate=candidate | release)
    refused("nothing to test")
