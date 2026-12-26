# SPDX-License-Identifier: AGPL-3.0-or-later
"""check-cycles on a candidate with the name of a setting that no report can show."""

from dataclasses import asdict
from pathlib import Path

import pytest

from lock_repo import Place
from new_settings import candidate_with, same_ratings, wheel_with
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.release import read_release
from test_cap_warnings import Check, check, every_part
from test_check_cycles import problems
from test_lock import in_repository

__all__ = ["check", "every_part", "problems"]  # fixtures

SAYS = (
    "cycles/01/cycle.json: a setting of the candidate has a name or a key that a report cannot "
    "show, so this plan cannot lock. A name needs printable characters, and no backtick and no pipe"
)
NAMES = ["odd`name", "odd|name", "odd\nname"]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("kind", ["in_repository", "engine"])
def test_it_is_a_problem_beside_the_others(
    kind: str,
    name: str,
    place: Place,
    check: Check,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wheel = None
    if kind == "engine":
        wheel = wheel_with(tmp_path / "engine.whl", **{name: 1})
        release = read_release(place.repo / "release.json")
        candidate = asdict(candidate_with(wheel, release, **{name: 1}))
    else:
        monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, {name: 0}, True))
        candidate = in_repository(place, setting={name: 1})
    # The other problem is a file that does not belong there.
    (place.repo / "cycles/01").mkdir(parents=True, exist_ok=True)
    (place.repo / "cycles/01/notes.txt").write_text("Ours.\n")
    found = check(wheel, rule="parameter-set", candidate=candidate)
    assert found.code == 1
    lines = found.err.splitlines()
    assert f"open-eval: {SAYS}" in lines
    assert any("notes.txt" in line for line in lines)
    assert "odd" not in f"{found.out}{found.err}"
    assert found.warnings == []


def test_a_name_that_only_repeats_the_release_is_no_problem(
    place: Place, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report lists what moves, and the lock takes this plan too."""
    code = InRepository(same_ratings, {"odd`name": 0, "w": 0}, True)
    monkeypatch.setitem(IN_REPOSITORY, "test", code)
    candidate = in_repository(place, setting={"odd`name": 0, "w": 1})
    found = check(rule="parameter-set", candidate=candidate)
    assert (found.code, len(found.warnings)) == (0, 1)
