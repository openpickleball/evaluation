# SPDX-License-Identifier: AGPL-3.0-or-later
"""Names and texts of a candidate's settings that no report could show side by side.

Each of them alone can be shown. A term or a code that runs from one into the next would only
be found at the score, when nobody can change it any more.
"""

from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from cycle_ends import with_plan
from lock_repo import TERM, Place
from new_settings import candidate_with, wheel_with
from open_evaluation.publish import IdentifierError
from open_evaluation.release import read_release
from open_evaluation.terms import ForbiddenTermError
from test_names_of_settings import check_refused

FIRST, SECOND = TERM.split()
NAMES = (f"a_{FIRST}", f"{SECOND}_b", "team_weight")


def plan_of(place: Place, folder: Path, **changes: Any) -> Path:
    """Merge the plan of an engine with these new settings, and return its wheel."""
    wheel = wheel_with(folder / "engine.whl", **changes)
    release = read_release(place.repo / "release.json")
    candidate = asdict(candidate_with(wheel, release, **changes))
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    return wheel


@pytest.mark.parametrize(
    "changes",
    [
        dict.fromkeys(NAMES, 0.4),  # three moved names are a list with a comma
        dict.fromkeys(NAMES[:2]),  # and so are two without a value
        dict.fromkeys(NAMES),
        dict.fromkeys(NAMES[:2]) | {"team_weight": 0.4},
    ],
)
def test_a_term_that_runs_from_one_name_into_the_next_stops_the_lock(
    changes: dict[str, Any], place: Place, tmp_path: Path
) -> None:
    wheel = plan_of(place, tmp_path, **changes)
    check_refused(place, ForbiddenTermError, FIRST, SECOND, candidate_wheel=wheel)


def test_a_code_that_runs_from_one_name_into_the_next_stops_the_lock(
    place: Place, tmp_path: Path
) -> None:
    wheel = plan_of(place, tmp_path, **dict.fromkeys(("p_7k3m", "z9x2")))
    check_refused(place, IdentifierError, "7k3m", "z9x2", candidate_wheel=wheel)


@pytest.mark.parametrize(
    "changes",
    [
        # In this order, or with a word between them, the report does not have the term.
        dict.fromkeys((f"a_{SECOND}", f"{FIRST}_b", "team_weight"), 0.4),
        dict.fromkeys(NAMES[:2], 0.4),
        {NAMES[0]: None, NAMES[1]: 0.4},
        dict.fromkeys(("a_limit", "b_limit", "c_limit", "d_limit"), 0.4),
    ],
)
def test_names_that_a_report_can_show_lock(
    changes: dict[str, Any], place: Place, tmp_path: Path
) -> None:
    wheel = plan_of(place, tmp_path, **changes)
    assert place.lock(1, candidate_wheel=wheel).record.rule == "parameter-set"


def test_a_term_from_a_reason_into_the_next_move_stops_the_lock(
    place: Place, tmp_path: Path
) -> None:
    changes = {"a_limit": 0.4, f"{SECOND}_b": 0.4}
    wheel = wheel_with(tmp_path / "engine.whl", **changes)
    release = read_release(place.repo / "release.json")
    move = {"setting": "a_limit", "from": None, "to": 0.4, "reason": f"We saw a {FIRST}"}
    with_plan(
        place,
        1,
        rule="parameter-set",
        candidate=asdict(candidate_with(wheel, release, **changes)),
        approved_moves=[move],
    )
    check_refused(place, ForbiddenTermError, FIRST, SECOND, candidate_wheel=wheel)
