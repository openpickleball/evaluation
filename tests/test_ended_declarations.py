# SPDX-License-Identifier: AGPL-3.0-or-later
"""The file that declares a cycle ended: its form, and what check-cycles lets through."""

import json
from collections.abc import Mapping

import pytest

from conftest import git
from cycle_ends import ended
from open_evaluation.check_cycles import check_cycles
from open_evaluation.ended import EndedCycle, EndedError, parse_ended
from score_repo import ScorePlace

LOCK_FILES = ("lock.md", "plan.md", "cycle.json")


def of(cycle: object = 2, reason: object = "It cannot finish.", **more: object) -> bytes:
    return json.dumps({"cycle": cycle, "reason": reason, **more}).encode()


@pytest.mark.parametrize(
    ("reason", "late"),
    [
        ("locked late", True),
        ("It cannot finish.", False),
        ("The lock was locked late", False),
        ("Memory ran out; see issue #31 (twice).", False),
    ],
)
def test_a_declaration_is_read(reason: str, late: bool) -> None:
    found = parse_ended(of(reason=reason), 2)
    assert found == EndedCycle(2, reason)
    assert found.locked_late == late


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "not valid JSON"),
        (b"[]", "one JSON object"),
        (b'{"cycle": 2}', "reason"),
        (of(more=1), "exactly these fields"),
        (of(cycle="2"), "cycle"),
        (of(cycle=3), "cycle must be 2"),
        (of(reason=None), "reason"),
        (of(reason=""), "printable ASCII"),
        (of(reason="  "), "printable ASCII"),
        (of(reason="One line.\nAnother."), "printable ASCII"),
        (of(reason="It stopp\u00e9d."), "printable ASCII"),
        (of(reason="Player P-ABCD-1234 left."), "form of a code"),
    ],
)
def test_a_wrong_declaration_is_refused(data: bytes, words: str) -> None:
    with pytest.raises(EndedError, match=words):
        parse_ended(data, 2)


@pytest.mark.parametrize(
    "reason",
    [
        "Locked late",
        "locked  late",
        " locked late",
        "locked late ",
        "LOCKED LATE",
        "locked late.",
        "locked-late",
        "Locked  late!",
    ],
)
def test_a_near_miss_of_locked_late_is_refused(reason: str) -> None:
    """Else a slip of the pen would leave the lock as one that counts."""
    with pytest.raises(EndedError, match='exactly "locked late"'):
        parse_ended(of(reason=reason), 2)


def problems(place: ScorePlace, files: Mapping[str, str | None]) -> list[str]:
    """What the check says of a pull request with these files, against main before it."""
    place.to_main()
    place.merge(dict(files))
    return check_cycles(place.repo, "HEAD^1")


@pytest.mark.parametrize("reason", ["locked late", "It cannot finish."])
def test_check_cycles_takes_a_right_declaration(reason: str, scoring: ScorePlace) -> None:
    assert problems(scoring, ended(1, reason)) == []


def test_the_pull_request_of_a_late_lock_does_not_have_to_be_merged(scoring: ScorePlace) -> None:
    scoring.to_main()
    scoring.merge({f"cycles/02/{name}": None for name in LOCK_FILES})
    assert problems(scoring, ended(2)) == []


@pytest.mark.parametrize(
    ("cycle", "reason", "words"),
    [
        (7, "locked late", "no tag cycle-07-lock"),
        (1, " ", "printable"),
        (1, "Locked  late", "exactly"),
        (1, "Player P-ABCD-1234 left.", "form of a code"),
    ],
)
def test_check_cycles_refuses_a_wrong_declaration(
    cycle: int, reason: str, words: str, scoring: ScorePlace
) -> None:
    [problem] = problems(scoring, ended(cycle, reason))
    assert problem.startswith(f"cycles/{cycle:02d}/ended.json: ")
    assert words in problem


@pytest.mark.parametrize("change", [ended(2, "Another."), {"cycles/02/ended.json": None}])
def test_a_declaration_that_is_on_main_stays(
    change: Mapping[str, str | None], scoring: ScorePlace
) -> None:
    assert problems(scoring, ended(2)) == []
    [problem] = problems(scoring, change)
    assert "neither change nor go away" in problem


def fetch_the_score(place: ScorePlace) -> None:
    git(place.repo, "fetch", "-q", "origin", "refs/tags/cycle-01-score:refs/tags/cycle-01-score")


def test_a_cycle_with_its_result_cannot_be_declared_ended(scored_place: ScorePlace) -> None:
    scored_place.to_main()
    fetch_the_score(scored_place)
    [problem] = problems(scored_place, ended(1, "It cannot finish."))
    assert "has its result" in problem


def test_a_result_that_came_at_the_same_moment_leaves_no_problem_for_later_ones(
    scoring: ScorePlace,
) -> None:
    """Else no pull request could ever be merged again."""
    assert problems(scoring, ended(1, "It cannot finish.")) == []
    main = git(scoring.repo, "rev-parse", "HEAD").strip()
    git(scoring.repo, "tag", "cycle-01-score", main)
    assert problems(scoring, {"another.md": "Something else.\n"}) == []


def test_the_check_of_corrections_and_reports_leaves_it_alone(scored_place: ScorePlace) -> None:
    """The folder of a scored cycle can only have what its score names, and this file."""
    place = scored_place
    place.to_main()
    place.merge(ended(1, "It cannot finish."))
    fetch_the_score(place)
    git(place.repo, "fetch", "-q", "origin", "refs/tags/cycle-01-score")
    files = git(place.repo, "show", "FETCH_HEAD:cycles/01/score.json")
    assert problems(place, {"cycles/01/score.json": files}) == []
