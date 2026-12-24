# SPDX-License-Identifier: AGPL-3.0-or-later
"""CI's check of release.json, which after the first lock only a ship can move."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from conftest import git
from open_evaluation.release import Release
from proposal import FIRST_RECORD, Proposals, release_text
from test_score_record import EVIDENCE, LOCKED, SHIP, SHIPPED, SUPERSEDED

OTHER = Release("1.2.0", "9" * 64, "v3", "8" * 16)
RELEASE = "release.json"
NEW = "cycles/02/engine-release.json"


@pytest.fixture
def proposals(repo: Path) -> Proposals:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    place = Proposals(repo)
    place.merge({RELEASE: release_text(LOCKED)})
    return place


@pytest.fixture
def locked(proposals: Proposals) -> Proposals:
    """A repository with two locked cycles, of which the second had a candidate."""
    proposals.lock(1)
    proposals.lock(2)
    return proposals


def engine_release(place: Proposals, **changes: object) -> dict[str, str]:
    """The files of an engine-release pull request for the second cycle, once it is scored."""
    fields = {
        "format": 1,
        "cycle": 2,
        "release": asdict(OTHER),
        "score_commit": git(place.repo, "rev-parse", "cycle-02-score").strip(),
        "data_version": EVIDENCE.data_version,
        "matches": 400,
        "largest_difference": 1e-12,
    }
    return {RELEASE: release_text(OTHER), NEW: json.dumps(fields | changes)}


def test_the_release_is_free_before_the_first_lock(proposals: Proposals) -> None:
    assert proposals.problems({RELEASE: release_text(OTHER)}) == []
    assert proposals.problems({RELEASE: "{}"}) == []
    assert proposals.problems({RELEASE: None}) == []


@pytest.mark.parametrize("field", asdict(OTHER))
def test_no_field_of_the_release_changes_after_a_lock(field: str, locked: Proposals) -> None:
    changed = replace(LOCKED, **{field: getattr(OTHER, field)})
    [problem] = locked.problems({RELEASE: release_text(changed)})
    assert problem.startswith(f"{RELEASE}: a cycle is locked")


def test_the_lock_of_any_cycle_fixes_the_release(proposals: Proposals) -> None:
    proposals.lock(3)
    [problem] = proposals.problems({RELEASE: release_text(OTHER)})
    assert problem.startswith(f"{RELEASE}: a cycle is locked")


def test_another_layout_of_the_same_release_passes(locked: Proposals) -> None:
    fields = dict(reversed(asdict(LOCKED).items()))
    assert locked.problems({RELEASE: json.dumps(fields)}) == []


@pytest.mark.parametrize("text", ["{}", "not JSON", None])
def test_a_release_that_cannot_be_read_is_found(text: str | None, locked: Proposals) -> None:
    [problem] = locked.problems({RELEASE: text})
    assert problem.startswith(f"{RELEASE}: ")
    assert "holds no release" in problem


# The pin of a ship.


def test_the_pin_of_a_decided_ship_passes(locked: Proposals) -> None:
    score = locked.score(SHIPPED)
    assert locked.problems({RELEASE: release_text(SHIP)}) == []
    # The report can come in the same pull request, and also before it.
    assert locked.problems({RELEASE: release_text(SHIP)} | score) == []
    locked.merge(score)
    assert locked.problems({RELEASE: release_text(SHIP)}) == []


def test_only_the_whole_release_of_the_ship_is_its_pin(locked: Proposals) -> None:
    locked.score(SHIPPED)
    for wrong in (OTHER, replace(SHIP, parameter_set="v9")):
        [problem] = locked.problems({RELEASE: release_text(wrong)})
        assert problem.startswith(f"{RELEASE}: ")
        assert "the ship that cycle 2 decided is not merged" in problem


def test_other_work_can_merge_before_the_pin(locked: Proposals) -> None:
    locked.score(SHIPPED)
    assert locked.problems({"notes.txt": "x\n"}) == []


def test_a_merged_ship_moves_the_release_only_once(locked: Proposals) -> None:
    locked.score(SHIPPED)
    locked.merge({RELEASE: release_text(SHIP)})
    for later in (LOCKED, OTHER):
        [problem] = locked.problems({RELEASE: release_text(later)})
        assert problem.startswith(f"{RELEASE}: a cycle is locked")


@pytest.mark.parametrize("record", [EVIDENCE, SUPERSEDED, replace(FIRST_RECORD, cycle=2)])
def test_a_cycle_that_ships_nothing_moves_no_release(record: object, locked: Proposals) -> None:
    locked.score(record)
    [problem] = locked.problems({RELEASE: release_text(SHIP)})
    assert problem.startswith(f"{RELEASE}: a cycle is locked")


def test_a_score_tag_that_cannot_be_read_stops_a_change(locked: Proposals) -> None:
    locked.tag("cycle-02-score")
    [problem] = locked.problems({RELEASE: release_text(OTHER)})
    assert problem.startswith(f"{RELEASE}: the tag cycle-02-score has no ")
    assert locked.problems({"notes.txt": "x\n"}) == []


def test_a_release_file_that_was_broken_can_only_become_a_ships_pin(locked: Proposals) -> None:
    locked.merge(locked.score(EVIDENCE))
    locked.merge({RELEASE: "{}"})
    assert locked.problems({"notes.txt": "x\n"}) == []
    [problem] = locked.problems(engine_release(locked))
    assert "before this change holds no release" in problem
    locked.score(replace(SHIPPED, cycle=1))
    assert locked.problems({RELEASE: release_text(SHIP)}) == []


# An engine release that repeats an evidence candidate.


def test_a_release_that_repeats_the_evidence_passes(locked: Proposals) -> None:
    score = locked.score(EVIDENCE)
    # The report of the cycle can still be on its way.
    assert locked.problems(engine_release(locked) | score) == []
    locked.merge(score)
    files = engine_release(locked)
    assert locked.problems(files) == []
    locked.merge(files)
    assert locked.problems({"notes.txt": "x\n"}) == []
    # Its record served once.
    [problem] = locked.problems({RELEASE: release_text(SHIP)})
    assert problem.startswith(f"{RELEASE}: a cycle is locked")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"format": 2}, "format must be 1"),
        ({"cycle": 1}, "cycle must be 2"),
        ({"release": asdict(SHIP)}, "another release"),
        ({"score_commit": "0" * 40}, "score_commit"),
        ({"data_version": "0" * 12}, "data_version"),
        ({"matches": 0}, "matches must be 1 or more"),
        ({"largest_difference": 1.1e-12}, "largest_difference"),
        ({"largest_difference": -1e-13}, "largest_difference"),
        ({"note": "more"}, "exactly these fields"),
    ],
)
def test_a_record_of_a_release_that_does_not_fit_is_found(
    changes: dict[str, object], reason: str, locked: Proposals
) -> None:
    locked.merge(locked.score(EVIDENCE))
    [problem] = locked.problems(engine_release(locked, **changes))
    assert problem.startswith(f"{NEW}: ")
    assert reason in problem


def test_a_version_that_is_not_final_is_found(locked: Proposals) -> None:
    locked.merge(locked.score(EVIDENCE))
    early = replace(OTHER, engine_version="1.2.0rc1")
    files = engine_release(locked, release=asdict(early)) | {RELEASE: release_text(early)}
    [problem] = locked.problems(files)
    assert problem.startswith(f"{NEW}: ")
    assert "final version" in problem


@pytest.mark.parametrize("record", [SUPERSEDED, replace(FIRST_RECORD, cycle=2)])
def test_a_cycle_without_evidence_lets_no_release_through(
    record: object, locked: Proposals
) -> None:
    locked.merge(locked.score(record))
    [problem] = locked.problems(engine_release(locked))
    assert problem.startswith(f"{NEW}: ")
    assert "evidence" in problem


def test_a_cycle_without_a_score_lets_no_release_through(locked: Proposals) -> None:
    locked.tag("cycle-02-score")
    files = engine_release(locked)
    git(locked.repo, "tag", "-d", "cycle-02-score")
    problems = locked.problems(files)
    assert [problem.partition(":")[0] for problem in problems] == [NEW, RELEASE]


def test_evidence_against_a_replaced_release_is_found(locked: Proposals) -> None:
    score = locked.score(replace(EVIDENCE, locked_release=SHIP))
    locked.merge(score)
    [problem] = locked.problems(engine_release(locked))
    assert problem.startswith(f"{NEW}: ")
    assert "no longer the current release" in problem


def test_a_release_with_the_locked_ones_engine_repeats_nothing(locked: Proposals) -> None:
    locked.merge(locked.score(EVIDENCE))
    renamed = replace(LOCKED, parameter_set="v9")
    files = engine_release(locked, release=asdict(renamed)) | {RELEASE: release_text(renamed)}
    [problem] = locked.problems(files)
    assert problem.startswith(f"{NEW}: ")
    assert "tested against" in problem


def test_an_unmerged_ship_comes_before_an_engine_release(locked: Proposals) -> None:
    locked.merge(locked.score(EVIDENCE))
    locked.score(replace(SHIPPED, cycle=1))
    [problem] = locked.problems(engine_release(locked))
    assert "the ship that cycle 1 decided is not merged" in problem
    # The pin itself needs no such record, so one beside it is a mistake.
    files = engine_release(locked) | {RELEASE: release_text(SHIP)}
    [problem] = locked.problems(files)
    assert problem.startswith(f"{NEW}: ")


def test_a_record_without_the_change_of_the_release_is_found(locked: Proposals) -> None:
    locked.merge(locked.score(EVIDENCE))
    [problem] = locked.problems({NEW: engine_release(locked)[NEW]})
    assert problem.startswith(f"{NEW}: ")
    assert "release.json does not change" in problem
