# SPDX-License-Identifier: AGPL-3.0-or-later
"""Approved moves past a change cap: the list in cycle.json, and what it covers."""

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config

from conftest import git
from cycle_ends import activity, ended, with_plan
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from no_parts import take_parts_out
from open_evaluation import lock
from open_evaluation.candidate_sections import (
    BUILDERS,
    Section,
    SectionError,
    build_sections,
)
from open_evaluation.change_caps import CapMove
from open_evaluation.criteria import APPROVED_MOVES, decide
from open_evaluation.cycle_plan import ApprovedMove, CyclePlanError, parse_cycle_plan, standard_plan
from open_evaluation.lock import LockError
from open_evaluation.publish import IdentifierError
from open_evaluation.release import EngineRecord, Release, read_release
from open_evaluation.terms import ForbiddenTermError
from proposal import release_text
from score_data import cycle_of, small_ledger
from test_candidate import changed_fingerprint, engine_candidate, make_wheel
from test_check_cycles import locked, plan_files, problems
from test_cycle_plan import FEATURE, NEW_SET, NO_CANDIDATE

__all__ = ["locked", "problems"]  # fixtures

SECOND = FIRST_LOCK + timedelta(weeks=1)
CHANGE = {"default_rating": 3.1}
MOVE = {"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": "Two | sources agree."}
CODE = "M-ABCD-0000-0101"


# The form of the list.


def moved(*moves: object, **changes: object) -> bytes:
    return json.dumps(NEW_SET | {"approved_moves": list(moves)} | changes).encode()


def test_a_plan_can_list_approved_moves() -> None:
    other = {"setting": "match_weights[league]", "from": 0.9, "to": 1, "reason": "Why."}
    switch = {"setting": "category_feeds_parent", "from": True, "to": False, "reason": "Why."}
    limit = {"setting": "connectivity_reliability_cap", "from": None, "to": 50, "reason": "Why."}
    formats = {"setting": "allowed_game_formats", "from": [["rally", 11]], "to": [], "reason": "W."}
    found = parse_cycle_plan(moved(MOVE, other, switch, limit, formats), 2).approved_moves
    assert found[0] == ApprovedMove("default_rating", 3.0, 3.1, "Two | sources agree.")
    assert [(one.setting, one.old, one.new) for one in found[1:]] == [
        ("match_weights[league]", 0.9, 1),
        ("category_feeds_parent", True, False),
        ("connectivity_reliability_cap", None, 50),
        ("allowed_game_formats", [["rally", 11]], []),
    ]


def test_a_plan_without_the_field_has_none() -> None:
    assert parse_cycle_plan(json.dumps(NEW_SET).encode(), 2).approved_moves == ()


STANDARD = json.dumps(
    json.loads(standard_plan(2, "stale_plan")[1]) | {"approved_moves": [MOVE]}
).encode()
WITH_ENDS = [
    ({"to": 3.0}, "another value than from"),
    ({"from": 3, "to": 3.0}, "another value than from"),
    ({"from": 0.0, "to": -0.0}, "another value than from"),
    ({"from": [1, 2], "to": [1.0, 2]}, "another value than from"),
    ({"from": None, "to": None}, "another value than from"),
    ({"to": "3.1"}, "same kind"),
    ({"to": True}, "same kind"),
    ({"from": False, "to": 1}, "same kind"),
    ({"to": [3.1]}, "same kind"),
    ({"from": {"a": 1}, "to": {"a": 2}}, "no mapping"),
    ({"to": {"a": 2}}, "no mapping"),
    ({"from": [{"a": 1}], "to": [{"a": 2}]}, "no mapping"),
    ({"setting": "match_weights[league]", "from": 0.9, "to": None}, "add or remove a key"),
    ({"setting": "match_weights[new]", "from": None, "to": 0.9}, "add or remove a key"),
]


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (moved(), "at least one move"),
        (json.dumps(NEW_SET | {"approved_moves": None}).encode(), "at least one move"),
        (json.dumps(NEW_SET | {"approved_moves": MOVE}).encode(), "at least one move"),
        (moved("default_rating"), "exactly these fields"),
        (moved({"setting": "k_min"}), "exactly these fields: setting, from, to, reason"),
        (moved(MOVE | {"cap": "10%"}), "exactly these fields"),
        (moved(MOVE, MOVE | {"to": 3.2}), "names a setting twice"),
        *((moved(MOVE | {"reason": one}), "must say why") for one in ("", " ", None, 3)),
        *(
            (moved(MOVE | {"setting": one}), "must name one setting")
            for one in ("K min", "", 3, "k_min[", "k_min[a][b]", "k_min[]", "k_min\n")
        ),
        *((moved(MOVE | ends), words) for ends, words in WITH_ENDS),
        # Python reads 1e999 as infinity, and json.loads would take NaN.
        *(
            (moved(MOVE | {"to": to}).replace(b"9.25", number), words)
            for to in (9.25, [9.25], [["rally", 9.25]])
            for number, words in ((b"1e999", "finite"), (b"-1e999", "finite"), (b"NaN", "."))
        ),
        (moved(MOVE | {"from": 9.25}).replace(b"9.25", b"1e999"), "finite"),
        (json.dumps(FEATURE | {"approved_moves": [MOVE]}).encode(), "only for the rule"),
        (json.dumps(NO_CANDIDATE | {"approved_moves": [MOVE]}).encode(), "only for the rule"),
        (STANDARD, "only for the rule"),
    ],
)
def test_other_forms_are_refused(data: bytes, words: str) -> None:
    with pytest.raises(CyclePlanError, match=words):
        parse_cycle_plan(data, 2)


def test_a_whole_number_of_any_size_is_finite() -> None:
    huge = 10**400
    [found] = parse_cycle_plan(moved(MOVE | {"to": huge}), 2).approved_moves
    assert found.new == huge


# What the list covers. The part of the report is invented, and the core judges its moves.

SETTING = "default_rating"


def approve(old: object, new: object, setting: str = SETTING) -> ApprovedMove:
    return ApprovedMove(setting, old, new, f"Why {setting}.")


def past(old: object, new: object, setting: str = SETTING, cap: str = "10%") -> CapMove:
    return CapMove(setting, cap, old, new)


@pytest.fixture
def caps(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Section]:
    """The check of the caps, from what an invented part gives and what the plan approves."""
    take_parts_out(monkeypatch)
    cycle = cycle_of(small_ledger())

    def check(
        *moves: CapMove, approved: tuple[ApprovedMove, ...] = (), says: Any = "broken"
    ) -> Section:
        plan = replace(cycle.plan, rule="parameter-set", approved_moves=approved)
        given = Section("Change caps", "The caps.\n", {}, {}, says, moves)
        monkeypatch.setitem(BUILDERS, "change_caps", lambda data: given)
        [found] = build_sections(replace(cycle, plan=plan))
        return found

    return check


@pytest.mark.parametrize(
    ("start", "to", "new", "covered"),
    [
        # Upward, at both ends, just inside and just beyond.
        (0.1, 0.2, 0.2, True),
        (0.1, 0.2, 0.1999999999999, True),
        (0.1, 0.2, 0.2000000000001, False),
        (0.1, 0.2, 0.1, True),
        (0.1, 0.2, 0.1000000000001, True),
        (0.1, 0.2, 0.0999999999999, False),
        # Downward.
        (0.2, 0.1, 0.1, True),
        (0.2, 0.1, 0.1000000000001, True),
        (0.2, 0.1, 0.0999999999999, False),
        (0.2, 0.1, 0.2, True),
        (0.2, 0.1, 0.1999999999999, True),
        (0.2, 0.1, 0.2000000000001, False),
        # Zero, negative numbers, and whole numbers beside others.
        (-0.1, 0.1, 0, True),
        (0, -5, -5.0, True),
        (0, -5, -5.1, False),
        (0, -5, 0.1, False),
        (4, 6, 5.5, True),
        (4, 6, True, False),
        (0, 2, True, False),
        (4, 6, None, False),
        (4, 6, "5", False),
        (4, 6, float("nan"), False),
        (4, 6, float("inf"), False),
        # Without an order only the value itself.
        (None, 5, 5, True),
        (None, 5, 5.0, True),
        (None, 5, 4, False),
        (None, 5, 6, False),
        (5, None, None, True),
        (5, None, 6, False),
        (False, True, True, True),
        (False, True, 1, False),
        ("a", "c", "c", True),
        ("a", "c", "b", False),
        ([1, 2], [1, 4], [1, 4], True),
        ([1, 2], [1, 4], [1.0, 4], True),
        ([1, 2], [1, 4], (1, 4), True),
        ([1, 2], [1, 4], [1, 3], False),
        ([1, 2], [1, 4], [True, 4], False),
        ([1, 2], [1, 4], [1, 4, 4], False),
        ([1, 2], [1, 4], {"1": 4}, False),
    ],
)
def test_what_an_approved_move_covers(
    start: object, to: object, new: object, covered: bool, caps: Callable[..., Section]
) -> None:
    found = caps(past(start, new), approved=(approve(start, to),))
    assert found.caps == ("approved" if covered else "broken")


def test_a_move_from_another_value_is_not_covered(caps: Callable[..., Section]) -> None:
    """As in a deviation on another release, for which nobody approved the move."""
    for start in (0.15, None, "0.1", True):
        assert caps(past(start, 0.2), approved=(approve(0.1, 0.2),)).caps == "broken"


def test_every_move_has_to_be_covered(caps: Callable[..., Section]) -> None:
    first, second = past(1, 2, "a"), past(1, 2, "b")
    one, both = (approve(1, 2, "a"),), (approve(1, 2, "a"), approve(1, 2, "b"))
    assert caps(first, approved=one).caps == "approved"
    assert caps(first, second, approved=both).caps == "approved"
    assert caps(first, second, approved=one).caps == "broken"
    assert caps(second, first, approved=one).caps == "broken"
    assert caps(first, second).caps == "broken"
    # One setting can go past two caps with one move.
    assert caps(first, past(1, 2, "a", "at most 1"), approved=one).caps == "approved"
    # A key of a mapping is a setting of its own.
    whole = past({"league": 1}, {"league": 2}, "a")
    assert caps(whole, approved=(approve(1, 2, "a[league]"),)).caps == "broken"


def test_the_table_shows_the_cap_the_move_and_the_reason(caps: Callable[..., Section]) -> None:
    moves = (past(1, 2, "a"), past(1, 3, "b", "no | move"), past(False, True, "c"))
    body = caps(*moves, approved=(approve(1, 2, "a"), approve(1, 2, "b"), approve(5, 6, "d"))).body
    assert body == (
        "The caps.\n\n"
        "| Setting | Cap | Move | Approved exception | Reason in the plan |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| `a` | 10% | 1 to 2 | yes, 1 to 2 | Why a. |\n"
        "| `b` | no \\| move | 1 to 3 | no, the plan approves only 1 to 2 | Why b. |\n"
        "| `c` | 10% | false to true | no | none |\n\n"
        "The plan in the lock also approves these moves past a cap. The candidate did not need "
        "them:\n\n"
        "- `d`: 5 to 6. The reason in the plan: Why d."
    )


@pytest.mark.parametrize("says", ["within", "none"])
def test_an_approved_move_that_was_not_needed_is_listed(
    says: str, caps: Callable[..., Section]
) -> None:
    found = caps(approved=(approve(1, 2, "a"),), says=says)
    assert found.caps == says
    assert "did not need them:\n\n- `a`: 1 to 2. The reason in the plan: Why a." in found.body
    assert "| --- |" not in found.body


@pytest.mark.parametrize("says", ["within", "broken", "none"])
def test_a_part_without_moves_stays_as_it_is(says: str, caps: Callable[..., Section]) -> None:
    found = caps(says=says)
    assert (found.caps, found.body.strip()) == (says, "The caps.")


@pytest.mark.parametrize(
    ("says", "moves", "approved", "words"),
    [
        # Only the core says that a move is approved.
        ("approved", (), (), "cannot say itself"),
        ("approved", (past(1, 2),), (approve(1, 2),), "cannot say itself"),
        ("within", (past(1, 2),), (approve(1, 2),), "no broken cap"),
        ("none", (past(1, 2),), (), "no broken cap"),
        ("broken", (), (approve(1, 2),), "gave no move"),
        (None, (past(1, 2),), (), "no result"),
    ],
)
def test_a_part_that_contradicts_itself_is_refused(
    says: object,
    moves: tuple[CapMove, ...],
    approved: tuple[ApprovedMove, ...],
    words: str,
    caps: Callable[..., Section],
) -> None:
    with pytest.raises(SectionError, match=words):
        caps(*moves, approved=approved, says=says)


def test_no_other_part_can_give_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    take_parts_out(monkeypatch)
    cycle = cycle_of(small_ledger())
    given = Section("Segments", "Text.", {}, {}, None, (past(1, 2),))
    monkeypatch.setitem(BUILDERS, "segments", lambda data: given)
    with pytest.raises(SectionError, match="moves past a cap"):
        build_sections(replace(cycle, plan=replace(cycle.plan, rule="feature")))


def test_the_sentence_is_in_the_method_word_for_word() -> None:
    method = " ".join(Path(__file__).parents[1].joinpath("METHOD.md").read_text().split())
    assert f'"{APPROVED_MOVES}"' in method
    given = {"brier": None, "log_loss": None, "reason": None}
    found = decide(
        rule="parameter-set", caps="approved", ships_directly=True, still_current=True, **given
    )
    assert [(one.passed, one.sentence) for one in found.criteria][2] == (True, APPROVED_MOVES)
    # The approval helps no other criterion.
    assert found.outcome == "does_not_ship"


# The pull request, and the lock.


def candidate_of(release: Release, change: Mapping[str, object] = CHANGE) -> dict[str, object]:
    return {
        "kind": "parameters",
        "parameter_set": release.parameter_set,
        "parameters": dict(change),
        "parameter_fingerprint": changed_fingerprint(dict(change)),
        "built_on": asdict(release),
    }


@pytest.fixture
def release(place: Place) -> Release:
    return read_release(place.repo / "release.json")


WRONG = [
    ({"from": 2.9}, LockError, "default_rating is 3.0 in the locked release"),
    ({"setting": "no_such_setting"}, LockError, "no single value no_such_setting"),
    ({"setting": "default_rating[a]"}, LockError, "no single value"),
    ({"setting": "match_weights"}, LockError, "no single value"),
    ({"setting": "match_weights[new]"}, LockError, "no single value"),
    ({"setting": "match_weights[league]"}, LockError, "is 0.9 in the locked release"),
    ({"setting": "version", "from": "1.0.0", "to": "2"}, LockError, "no single value"),
    ({"setting": "params_version", "from": "v2", "to": "v3"}, LockError, "no single value"),
    ({"reason": f"See {CODE}."}, IdentifierError, "form of a code"),
    (
        {"setting": "params_version", "from": "v2", "to": CODE},
        (LockError, IdentifierError),
        "no single value|form of a code",
    ),
]


@pytest.mark.parametrize(("changes", "error", "words"), WRONG)
def test_a_wrong_move_is_refused_before_the_lock(
    changes: dict[str, object],
    error: type[Exception],
    words: str,
    place: Place,
    release: Release,
    problems: Callable[..., list[str]],
) -> None:
    plan = {
        "rule": "parameter-set",
        "candidate": candidate_of(release),
        "approved_moves": [MOVE | changes],
    }
    [found] = problems(plan_files(place, **plan))
    assert any(word in found for word in words.split("|"))
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **plan)
    before = place.state()
    with pytest.raises(error, match=words):
        place.lock(1)
    assert place.state() == before


def test_a_forbidden_term_in_a_reason_stops_the_lock(
    place: Place, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(text: str, where: str, hashes: object) -> None:
        if "secret" in text:
            raise ForbiddenTermError(where)

    monkeypatch.setattr("open_evaluation.publish.check_text", refuse)
    moves = [MOVE | {"reason": "A secret."}]
    with_plan(place, 1, rule="parameter-set", candidate=candidate_of(release), approved_moves=moves)
    with pytest.raises(ForbiddenTermError, match="the approved move of default_rating in cycles"):
        place.lock(1)


@pytest.mark.parametrize("kind", ["parameters", "engine"])
def test_right_moves_pass_the_pull_request(
    kind: str,
    place: Place,
    release: Release,
    problems: Callable[..., list[str]],
    tmp_path: Path,
) -> None:
    candidate = candidate_of(release)
    if kind == "engine":
        wheel = make_wheel(tmp_path / "engine.whl")
        changes = {"parameters": CHANGE, "parameter_fingerprint": changed_fingerprint(CHANGE)}
        candidate = asdict(engine_candidate(wheel, built_on=release, **changes))
    plan = {"rule": "parameter-set", "candidate": candidate}
    # The second one is not needed, and it is a single value of a mapping.
    other = {"setting": "match_weights[league]", "from": 0.9, "to": 0.5, "reason": "Why."}
    assert problems(plan_files(place, **plan, approved_moves=[MOVE, other])) == []
    [found] = problems(plan_files(place, **plan, approved_moves=[MOVE | {"from": 2.9}]))
    assert "default_rating is 3.0 in the locked release" in found


def test_the_moves_of_a_stale_plan_are_not_compared(
    place: Place, release: Release, problems: Callable[..., list[str]]
) -> None:
    """The lock replaces that plan, and its moves start at the values of another release."""
    old = candidate_of(replace(release, engine_version="0.9.0"))
    plan = {"rule": "parameter-set", "candidate": old, "approved_moves": [MOVE | {"from": 2.9}]}
    assert problems(plan_files(place, **plan)) == []
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **plan)
    assert place.lock(1).record.standard_plan_reason == "stale_plan"


# After the lock.

CHANGED = {
    "added": [
        MOVE,
        {"setting": "k_min", "from": 0.24604316546762586, "to": 0.23, "reason": "Why."},
    ],
    "widened": [MOVE | {"to": 3.2}],
    "reworded": [MOVE | {"reason": "Another one."}],
    "removed": None,
}


@pytest.fixture
def approved_plan(release: Release) -> dict[str, object]:
    return {
        "rule": "parameter-set",
        "candidate": candidate_of(release),
        "approved_moves": [MOVE],
    }


def with_moves(plan: Mapping[str, object], moves: object) -> dict[str, object]:
    """The plan with these moves, or without the field."""
    changed = dict(plan) | {"approved_moves": moves}
    return {name: value for name, value in changed.items() if value is not None}


@pytest.mark.parametrize("how", CHANGED)
def test_main_takes_no_other_list_after_the_lock(
    how: str,
    place: Place,
    approved_plan: dict[str, object],
    problems: Callable[..., list[str]],
) -> None:
    with_plan(place, 1, **approved_plan)
    place.lock(1)
    files = plan_files(place, **with_moves(approved_plan, CHANGED[how]))
    found = problems(files)
    assert any("cycles/01/cycle.json" in one and "cycle 1 is locked" in one for one in found)


@pytest.mark.parametrize("how", CHANGED)
def test_the_plan_after_a_late_lock_has_the_same_list(
    how: str, place: Place, approved_plan: dict[str, object]
) -> None:
    late = activity({1: FIRST_LOCK})
    with_plan(place, 1, **approved_plan)
    assert place.lock(1).record.standard_plan_reason is None
    place.merge(ended(1))
    with_plan(place, 2, **with_moves(approved_plan, CHANGED[how]))
    before = place.state()
    with pytest.raises(LockError, match="only in cycle and"):
        place.lock(2, FakeClock(at(SECOND)), lock_times=late)
    assert place.state() == before
    with_plan(place, 2, **approved_plan)
    assert place.lock(2, FakeClock(at(SECOND)), lock_times=late).record.rule == "parameter-set"


@pytest.mark.parametrize("still", [True, False])
def test_a_plan_that_became_stale_can_come_back_only_with_moves_that_still_start_right(
    still: bool,
    place: Place,
    release: Release,
    approved_plan: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with_plan(place, 1, **approved_plan)
    place.lock(1)
    place.merge(ended(1))
    new = replace(release, engine_version="9.0.0")
    place.merge({"release.json": release_text(new)})
    monkeypatch.setattr(lock, "check_engine_against", lambda *args: EngineRecord(new, "2" * 64))
    with_plan(place, 2, **approved_plan)
    options = {"clock": FakeClock(at(SECOND)), "lock_times": activity({1: FIRST_LOCK})}
    if still:
        with pytest.raises(LockError, match="Merge the same plan with these values"):
            place.lock(2, **options)
        return
    real = Config.published
    other = replace(real(release.parameter_set), default_rating=3.05)
    monkeypatch.setattr(Config, "published", lambda name: other)
    assert place.lock(2, **options).record.standard_plan_reason == "stale_plan"
