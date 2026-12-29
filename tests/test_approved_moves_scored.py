# SPDX-License-Identifier: AGPL-3.0-or-later
"""Approved moves past a change cap in a score: its criteria, its record and its report.

This package has no change caps yet, so an invented part gives the moves past one.
"""

import json
from collections.abc import Callable, Iterator, Mapping
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from conftest import git, match_id
from few_matches import Publisher, few_cycle, make_parts, part
from lock_repo import Place
from open_evaluation import lock
from open_evaluation.candidate_sections import BUILDERS, Section
from open_evaluation.change_caps import CapMove
from open_evaluation.criteria import APPROVED_MOVES, BROKE_CAPS, NO_CAPS, NO_GAIN, WITHIN_CAPS
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import ApprovedMove, ParametersCandidate
from open_evaluation.publish import IdentifierError
from open_evaluation.release import read_release
from open_evaluation.score_sources import ScoreError
from score_repo import ScorePlace, build_scoring, copy_scoring, published
from test_candidate import changed_fingerprint, engine_candidate, make_wheel
from test_check_cycles import plan_files, problems
from test_score_candidate import parameters, parameters_template, plan

__all__ = ["parameters", "parameters_template", "problems"]  # fixtures

CHANGE = {"default_rating": 3.1}
MOVE = {"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": "Two | sources agree."}
UNUSED = {"setting": "k_min", "from": 0.24604316546762586, "to": 0.05, "reason": "Just in case."}
TABLE = "| Setting | Cap | Move | Approved exception | Reason in the plan |"
DEVIATION = "cycles/01/deviation-1"
UNCHECKED = "Approved moves past the change caps"
HELD = ("stayed within", "check: within")


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


type Caps = Callable[..., None]


@pytest.fixture
def caps(monkeypatch: pytest.MonkeyPatch) -> Caps:
    """Put a check of the caps in place that finds these moves past one."""

    def put(*moves: CapMove, says: str = "broken") -> None:
        found = Section("Change caps", "The caps.", {}, {}, says, moves)
        monkeypatch.setitem(BUILDERS, "change_caps", lambda data: found)

    return put


def past(new: float, setting: str = "default_rating") -> CapMove:
    return CapMove(setting, "no move", 3.0, new)


def with_moves(template: Place, *moves: Mapping[str, object]) -> dict[str, object]:
    release = read_release(template.repo / "release.json")
    candidate = ParametersCandidate(
        "parameters", release.parameter_set, CHANGE, changed_fingerprint(CHANGE), release
    )
    return plan("parameter-set", asdict(candidate)) | {"approved_moves": list(moves)}


@pytest.fixture(scope="module")
def approved_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """Cycle 1 tests another start rating, and its plan approves two moves."""
    folder = tmp_path_factory.mktemp("approved")
    return build_scoring(lock_template, folder, with_moves(lock_template, MOVE, UNUSED))


@pytest.fixture
def approved(approved_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(approved_template, tmp_path / "approved")


def change_plan(place: ScorePlace, **changes: object) -> None:
    """Stand on a commit whose cycle.json got these changes after the lock."""
    path = place.repo / "cycles/01/cycle.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))
    git(place.repo, "commit", "-qam", "Change the plan")


# The result.


@pytest.mark.parametrize(
    ("moves", "says", "passed", "sentence"),
    [
        ((past(3.1),), "broken", True, APPROVED_MOVES),
        ((past(3.2),), "broken", False, BROKE_CAPS),
        ((past(3.1), past(9.0, "rd_max")), "broken", False, BROKE_CAPS),
        ((), "within", True, WITHIN_CAPS),
        ((), "none", None, NO_CAPS),
    ],
)
def test_the_criterion_says_how_the_caps_were_kept(
    moves: tuple[CapMove, ...],
    says: str,
    passed: bool | None,
    sentence: str,
    approved: ScorePlace,
    caps: Caps,
) -> None:
    caps(*moves, says=says)
    scored = approved.score()
    record = approved.public_record()
    # This candidate shows no gain, and no approval helps it there.
    assert [one.passed for one in record.criteria] == [False, True, passed]
    assert record.outcome == "does_not_ship"
    text = approved.report(scored.commit)
    assert NO_GAIN in text
    sentences = (APPROVED_MOVES, BROKE_CAPS, WITHIN_CAPS, NO_CAPS)
    assert [one for one in sentences if one in text] == [sentence]
    if moves:
        assert not any(words in text for words in HELD)


def test_the_report_shows_each_approved_move(approved: ScorePlace, caps: Caps) -> None:
    caps(past(3.1))
    text = approved.report(approved.score().commit)
    shown = part(text, "Change caps")
    assert TABLE in shown
    assert (
        "| `default_rating` | no move | 3.0 to 3.1 | yes, 3.0 to 3.1 | Two \\| sources agree. |"
    ) in shown
    assert "The candidate did not need them:\n\n- `k_min`: 0.24604316546762586 to 0.05." in shown
    assert "Just in case." in shown
    assert UNCHECKED not in text


def test_an_approved_move_that_is_too_small_is_shown_too(approved: ScorePlace, caps: Caps) -> None:
    caps(past(3.2))
    shown = part(approved.report(approved.score().commit), "Change caps")
    assert "| 3.0 to 3.2 | no, the plan approves only 3.0 to 3.1 | Two \\| sources" in shown
    assert "yes" not in shown


def test_the_list_changes_nothing_else(
    approved: ScorePlace, parameters: ScorePlace, caps: Caps
) -> None:
    """The same data and candidate, with approved moves and without."""
    caps(past(3.1))
    commits = [place.score().commit for place in (approved, parameters)]
    with_list, without = (place.public_record() for place in (approved, parameters))
    assert with_list.criteria[:2] == without.criteria[:2]
    assert (with_list.criteria[2].passed, without.criteria[2].passed) == (True, False)
    assert with_list.numbers_withheld == without.numbers_withheld
    predictions = "candidate_predictions_sha256"
    assert getattr(with_list, predictions) == getattr(without, predictions)
    tables = [name for name in with_list.files if name != "report.md"]
    assert len(tables) > 5
    for name in tables:
        assert with_list.files[name] == without.files[name]
    one, other = (
        place.report(commit) for place, commit in zip((approved, parameters), commits, strict=True)
    )
    for title in ("The candidate against the locked release", "In plain language"):
        assert part(one, title) == part(other, title)


# A candidate that is not tested, and a check that is not made.


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("few")))


def few(scored: int, declined: int) -> CycleData:
    data = few_cycle(scored, candidate=range(declined))
    move = ApprovedMove("default_rating", 3.0, 3.1, "Two | sources agree.")
    return replace(data, plan=replace(data.plan, approved_moves=(move,)))


@pytest.mark.parametrize("deviation", [False, True])
@pytest.mark.parametrize(("scored", "declined"), [(0, 0), (19, 0), (40, 21), (40, 40)])
def test_the_moves_of_a_candidate_that_is_not_tested_are_facts_of_the_plan(
    scored: int, declined: int, deviation: bool, publisher: Publisher, caps: Caps
) -> None:
    caps(past(3.1))
    text = publisher(few(scored, declined), deviation=deviation).text
    shown = part(text, UNCHECKED)
    assert "The plan in the lock approves these moves past a cap." in shown
    assert "no check of the change caps" in shown
    assert "- `default_rating`: 3.0 to 3.1. The reason in the plan: Two \\| sources agree." in shown
    for words in (*HELD, APPROVED_MOVES, "did not need", "yes, 3.0", TABLE):
        assert words not in text


def test_a_candidate_with_20_matches_of_both_sides_has_its_check(
    publisher: Publisher, caps: Caps
) -> None:
    caps(past(3.1))
    text = publisher(few(40, 20)).text
    assert UNCHECKED not in text
    assert APPROVED_MOVES in text and TABLE in text


def test_a_deviation_without_the_part_says_that_there_was_no_check(
    approved: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(BUILDERS, "change_caps")
    with pytest.raises(ScoreError, match="cannot make these parts"):
        approved.score()
    git(approved.repo, "commit", "-q", "--allow-empty", "-m", "Another commit")
    change_plan(approved, reason="Another reason.")
    text = approved.report(approved.score(deviation="Why.").commit, folder=DEVIATION)
    shown = part(text, UNCHECKED)
    assert "- `default_rating`: 3.0 to 3.1" in shown and "`k_min`" in shown
    assert not any(words in text for words in (*HELD, "did not need"))


# A deviation is judged by the list in the lock.


def test_a_deviation_after_the_result_says_what_the_moves_were(
    approved: ScorePlace, caps: Caps
) -> None:
    caps(past(3.1))
    approved.score()
    text = approved.report(approved.score(deviation="Again.").commit, folder=DEVIATION)
    assert (
        "Result of the change-cap check: past the caps, only by moves that the maintainer "
        "approved before the lock."
    ) in text
    assert "| yes, 3.0 to 3.1 |" in part(text, "Change caps")
    assert not any(words in text for words in (*HELD, APPROVED_MOVES))


ADDED = {"setting": "rd_max", "from": 0.8, "to": 9.0, "reason": "Added later."}


@pytest.mark.parametrize(
    ("moves", "found", "result", "row"),
    [
        # A move that was added after the lock covers nothing.
        ([MOVE, UNUSED, ADDED], CapMove("rd_max", "no move", 0.8, 9.0), "broken", "| no | none |"),
        # Neither does one that was widened, and what the lock approves is shown.
        (
            [MOVE | {"to": 3.2, "reason": "Wider."}, UNUSED],
            past(3.2),
            "broken",
            "| no, the plan approves only 3.0 to 3.1 | Two \\| sources agree. |",
        ),
        # A move that was removed or reworded after the lock still counts as the lock has it.
        ([UNUSED], past(3.1), "past the caps", "| yes, 3.0 to 3.1 | Two \\| sources agree. |"),
        (
            [MOVE | {"reason": "Wider."}],
            past(3.1),
            "past the caps",
            "| yes, 3.0 to 3.1 | Two \\| sources agree. |",
        ),
    ],
)
def test_only_the_list_of_the_lock_counts(
    moves: list[dict[str, object]],
    found: CapMove,
    result: str,
    row: str,
    approved: ScorePlace,
    caps: Caps,
) -> None:
    caps(found)
    approved.fail_locked()
    change_plan(approved, approved_moves=moves)
    text = approved.report(approved.score(deviation="Another list.").commit, folder=DEVIATION)
    assert "cycles/01/cycle.json: the sha256 is" in text
    assert f"Result of the change-cap check: {result}" in text
    assert row in part(text, "Change caps")
    for words in ("Added later", "Wider"):
        assert words not in text


def test_a_plan_that_the_lock_did_not_use_approves_nothing(
    scoring: ScorePlace, lock_template: Place, caps: Caps
) -> None:
    """The cycle locked with the standard plan, and a later commit has a plan with a list."""
    caps(past(3.1))
    scoring.fail_locked()
    change_plan(scoring, **with_moves(lock_template, MOVE) | {"standard_plan": False})
    text = scoring.report(scoring.score(deviation="A plan.").commit, folder=DEVIATION)
    assert "Result of the change-cap check: broken." in text
    assert "| no | none |" in part(text, "Change caps")
    assert "sources agree" not in text


def test_a_deviation_without_the_candidate_still_names_the_moves(approved: ScorePlace) -> None:
    approved.fail_locked()
    path = approved.repo / "cycles/01/cycle.json"
    fields = json.loads(path.read_text()) | {"rule": "none", "candidate": None}
    del fields["approved_moves"]
    path.write_text(json.dumps(fields))
    git(approved.repo, "commit", "-qam", "Take the candidate out")
    text = approved.report(approved.score(deviation="Without it.").commit, folder=DEVIATION)
    assert "- `default_rating`: 3.0 to 3.1" in part(text, UNCHECKED)


def test_a_deviation_with_a_list_for_another_release_is_refused(approved: ScorePlace) -> None:
    approved.fail_locked()
    change_plan(approved, approved_moves=[MOVE | {"from": 2.9}])
    before = approved.state()
    with pytest.raises(ScoreError, match="default_rating is 3.0 in the locked release"):
        approved.score(deviation="Why.")
    assert approved.state() == before


@pytest.mark.parametrize(("code", "stops"), [(match_id(101), True), ("M-ABCD-0000-0101", False)])
def test_a_reason_that_older_code_locked_stops_a_score_only_with_a_known_code(
    code: str, stops: bool, lock_template: Place, tmp_path: Path, no_flush: None, caps: Caps
) -> None:
    """As for the plan's own reason. Nobody can change it any more."""
    caps(past(3.1))
    fields = with_moves(lock_template, MOVE | {"reason": f"See {code}."})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(lock, "check_reason", lambda *args: None)
        place = build_scoring(lock_template, tmp_path / "cycle", fields)
    if stops:
        with pytest.raises(IdentifierError, match="approved move of default_rating: holds 1 code"):
            place.score()
    else:
        assert place.score().record is not None


# An engine candidate, from its plan to its report.


def test_an_engine_candidate_with_approved_moves_is_judged(
    lock_template: Place,
    place: Place,
    problems: Callable[..., list[str]],
    tmp_path: Path,
    no_flush: None,
    caps: Caps,
) -> None:
    caps(past(3.1))
    wheel = make_wheel(tmp_path / "engine.whl")
    release = read_release(lock_template.repo / "release.json")
    changes = {"parameters": CHANGE, "parameter_fingerprint": changed_fingerprint(CHANGE)}
    candidate = asdict(engine_candidate(wheel, built_on=release, **changes))
    fields = plan("parameter-set", candidate) | {"approved_moves": [MOVE]}
    assert problems(plan_files(place, **fields)) == []
    place = build_scoring(lock_template, tmp_path / "cycle", fields, wheel)
    options = {"candidate_wheel": wheel, "index": published(wheel)}
    text = place.report(place.score(**options).commit)
    record = place.public_record()
    assert [one.passed for one in record.criteria] == [False, True, True]
    assert APPROVED_MOVES in text and WITHIN_CAPS not in text
    assert "| yes, 3.0 to 3.1 | Two \\| sources agree. |" in part(text, "Change caps")
