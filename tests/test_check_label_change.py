# SPDX-License-Identifier: AGPL-3.0-or-later
"""CI's check of label-changes/, whose records let a release ship that changes only a label."""

import hashlib
import json
from dataclasses import asdict, replace

import pytest
from open_engine import Config

from conftest import git
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.label_change import record_file
from open_evaluation.label_matches import made_up_matches
from open_evaluation.release import Release
from proposal import Proposals, release_text
from test_candidate import changed_fingerprint
from test_check_release import NEW, OTHER, RELEASE, engine_release, locked, proposals
from test_score_candidate import plan
from test_score_record import EVIDENCE, LOCKED, SHIP, SHIPPED, SUPERSEDED

__all__ = ["locked", "proposals"]  # fixtures

FIRST = record_file(1)
LATER = replace(OTHER, engine_version="1.3.0", wheel_sha256="a" * 64)


@pytest.fixture(scope="module")
def made_up() -> dict[str, object]:
    sha256 = hashlib.sha256(made_up_matches()).hexdigest()
    return {"sha256": sha256, "matches": 6996, "players": 208, "predicted": 6990}


@pytest.fixture
def fields(made_up: dict[str, object]) -> dict[str, object]:
    """The record of a check that found OTHER equal to the release on main."""
    return {
        "format": 1,
        "number": 1,
        "release": asdict(OTHER),
        "replaces": asdict(LOCKED),
        "reason": "The threshold of established moves.",
        "made_up": made_up,
        "export": {"data_version": "a" * 12, "matches": 40, "players": 8, "predicted": 38},
    }


def proposal(
    fields: dict[str, object], moves_to: Release = OTHER, name: str = FIRST, **changes: object
) -> dict[str, str]:
    """The files of a pull request that moves the release with this record."""
    return {RELEASE: release_text(moves_to), name: json.dumps(fields | changes)}


def lock_with_candidate(place: Proposals, cycle: int) -> None:
    change = {"default_rating": 3.6}
    built_on = Release("1.1.0", "1" * 64, "v1", Config.published("v1").parameter_fingerprint())
    candidate = ParametersCandidate(
        "parameters", built_on.parameter_set, change, changed_fingerprint(change), built_on
    )
    data = plan("parameter-set", asdict(candidate)) | {"cycle": cycle}
    folder = f"cycles/{cycle:02d}"
    files = {f"{folder}/plan.md": "Ours.\n", f"{folder}/cycle.json": json.dumps(data)}
    place.tag(f"cycle-{cycle:02d}-lock", place.merge(files | {f"{folder}/lock.md": "A lock.\n"}))


# What passes.


@pytest.mark.parametrize("changes", [{}, {"export": None}])
def test_a_release_with_its_record_passes(
    changes: dict[str, object], fields: dict[str, object], locked: Proposals
) -> None:
    files = proposal(fields, **changes)
    assert locked.problems(files) == []
    locked.merge(files)
    assert locked.problems({"notes.txt": "x\n"}) == []
    # Its record served once, and the next change needs the next one.
    [problem] = locked.problems({RELEASE: release_text(LATER)})
    assert problem.startswith(f"{RELEASE}: a cycle is locked")
    second = fields | {"number": 2, "release": asdict(LATER), "replaces": asdict(OTHER)}
    assert locked.problems(proposal(second, LATER, record_file(2))) == []


def test_a_record_before_the_first_lock_has_to_be_right_too(
    fields: dict[str, object], proposals: Proposals
) -> None:
    """The release is free then, but the first report would name the change."""
    assert proposals.problems(proposal(fields)) == []
    [problem] = proposals.problems(proposal(fields, replaces=asdict(SHIP)))
    assert problem.startswith(f"{FIRST}: ")


def test_the_message_without_a_record_names_every_way(locked: Proposals) -> None:
    [problem] = locked.problems({RELEASE: release_text(OTHER)})
    assert "open-eval check-engine-release" in problem
    assert "open-eval check-label-change" in problem


# A record that is wrong.


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"format": 2}, "format must be 1"),
        ({"number": 2}, "number must be 1"),
        ({"release": asdict(SHIP)}, "another release"),
        ({"release": asdict(replace(OTHER, parameter_set="v9"))}, "another release"),
        ({"replaces": asdict(SHIP)}, "replaces"),
        ({"reason": "After M-TEST-9999-0001"}, "form of a code"),
        ({"note": "more"}, "exactly these fields"),
    ],
)
def test_a_record_that_does_not_fit_is_found(
    changes: dict[str, object], says: str, fields: dict[str, object], locked: Proposals
) -> None:
    [problem] = locked.problems(proposal(fields, **changes))
    assert problem.startswith(f"{FIRST}: ")
    assert says in problem
    assert "TEST" not in problem


@pytest.mark.parametrize("change", [{"sha256": "0" * 64}, {"matches": 6997}, {"players": 192}])
def test_other_made_up_matches_are_found(
    change: dict[str, object], fields: dict[str, object], locked: Proposals
) -> None:
    [problem] = locked.problems(proposal(fields, made_up=fields["made_up"] | change))
    assert problem.startswith(f"{FIRST}: ")
    assert "made-up matches" in problem


def test_an_early_version_and_the_same_release_are_found(
    fields: dict[str, object], locked: Proposals
) -> None:
    early = replace(OTHER, engine_version="1.2.0rc1")
    [problem] = locked.problems(proposal(fields, early, release=asdict(early)))
    assert "final version" in problem
    renamed = replace(LOCKED, parameter_set="v9")
    [problem] = locked.problems(proposal(fields, renamed, release=asdict(renamed)))
    assert "is the current one" in problem


def test_a_release_file_that_was_broken_is_replaced_by_no_record(
    fields: dict[str, object], locked: Proposals
) -> None:
    locked.merge({RELEASE: "{}"})
    [problem] = locked.problems(proposal(fields))
    assert problem.startswith(f"{FIRST}: ")
    assert "before this change holds no release" in problem


# The names in the folder.


def test_a_missing_number_is_found(fields: dict[str, object], locked: Proposals) -> None:
    [problem] = locked.problems(proposal(fields, name=record_file(2), number=2))
    assert problem.startswith(f"{record_file(2)}: ")
    assert FIRST in problem


def test_two_records_for_one_change_are_found(fields: dict[str, object], locked: Proposals) -> None:
    second = {record_file(2): json.dumps(fields | {"number": 2})}
    [problem] = locked.problems(proposal(fields) | second)
    assert problem.startswith(f"{record_file(2)}: ")
    assert "one record" in problem


@pytest.mark.parametrize("name", ["1.json", "001.json", "00.json", "README.md", "a/01.json"])
def test_another_file_in_the_folder_is_found(name: str, locked: Proposals) -> None:
    [problem] = locked.problems({f"label-changes/{name}": "x\n"})
    assert problem.startswith(f"label-changes/{name}: only the records 01.json, 02.json")


def test_a_published_record_neither_changes_nor_goes_away(
    fields: dict[str, object], locked: Proposals
) -> None:
    files = proposal(fields)
    locked.merge(files)
    for text in (None, files[FIRST] + "\n"):
        [problem] = locked.problems({FIRST: text})
        assert problem.startswith(f"{FIRST}: this record is published")


def test_a_link_and_a_name_in_other_case_are_found(locked: Proposals) -> None:
    [problem] = locked.problems({"Label-Changes/01.json": "{}"})
    assert problem == "Label-Changes: this name differs only in case from label-changes"
    git(locked.repo, "switch", "-q", "--detach", "main")
    (locked.repo / "label-changes").mkdir()
    (locked.repo / FIRST).symlink_to("../release.json")
    problems = locked.problems_here()
    assert f"{FIRST}: only a regular file can be here, and no link or submodule" in problems


# A record that goes with something else.


def test_a_record_without_a_change_of_the_release_is_found(
    fields: dict[str, object], locked: Proposals
) -> None:
    files = proposal(fields)
    del files[RELEASE]
    [problem] = locked.problems(files)
    assert problem.startswith(f"{FIRST}: {RELEASE} does not change")


def test_a_record_beside_the_pin_of_a_ship_is_found(
    fields: dict[str, object], locked: Proposals
) -> None:
    locked.score(SHIPPED)
    [problem] = locked.problems(proposal(fields, SHIP, release=asdict(SHIP)))
    assert problem.startswith(f"{FIRST}: {RELEASE} is the pin of a ship")


def test_a_record_beside_an_engine_release_is_found(
    fields: dict[str, object], locked: Proposals
) -> None:
    locked.merge(locked.score(EVIDENCE))
    [problem] = locked.problems(engine_release(locked) | proposal(fields))
    assert problem.startswith(f"{FIRST}: ")
    assert NEW in problem


# What holds the merge up.


def test_an_unmerged_ship_comes_first(fields: dict[str, object], locked: Proposals) -> None:
    locked.score(SHIPPED)
    [problem] = locked.problems(proposal(fields))
    assert problem.startswith(f"{RELEASE}: ")
    assert "the ship that cycle 2 decided is not merged" in problem


def test_a_locked_candidate_without_a_result_comes_first(
    fields: dict[str, object], locked: Proposals
) -> None:
    lock_with_candidate(locked, 3)
    [problem] = locked.problems(proposal(fields))
    assert problem.startswith(f"{FIRST}: cycle 3 has a candidate")
    # A declaration counts once it is on main.
    ended = {"cycles/03/ended.json": json.dumps({"cycle": 3, "reason": "It could not finish."})}
    [problem] = locked.problems(proposal(fields) | ended)
    assert "cycle 3 has a candidate" in problem
    locked.merge(ended)
    assert locked.problems(proposal(fields)) == []


def test_a_declaration_that_is_not_valid_ends_nothing(
    fields: dict[str, object], locked: Proposals
) -> None:
    lock_with_candidate(locked, 3)
    locked.merge({"cycles/03/ended.json": "{}"})
    [problem] = locked.problems(proposal(fields))
    assert "cycle 3 has a candidate" in problem


def test_a_scored_candidate_holds_nothing_up(fields: dict[str, object], locked: Proposals) -> None:
    lock_with_candidate(locked, 3)
    locked.score(replace(SUPERSEDED, cycle=3))
    assert locked.problems(proposal(fields)) == []


def test_a_locked_plan_that_cannot_be_read_holds_the_merge_up(
    fields: dict[str, object], locked: Proposals
) -> None:
    locked.tag("cycle-03-lock", locked.commit({"cycles/03/cycle.json": "{}"}))
    [problem] = locked.problems(proposal(fields))
    assert "cycle 3 has a candidate" in problem
