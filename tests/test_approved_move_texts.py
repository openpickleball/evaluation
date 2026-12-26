# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the texts of approved moves may hold, and what a report and a refusal say of the moves."""

import json
import shutil
from collections.abc import Callable, Mapping
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from open_engine import Config

from conftest import git, match_id
from cycle_ends import with_plan
from few_matches import make_parts, part
from lock_repo import TERM, Place
from open_evaluation import lock, score_sources
from open_evaluation.change_caps import CapMove, judge, report_moves
from open_evaluation.criteria import BROKE_CAPS
from open_evaluation.cycle_plan import ApprovedMove
from open_evaluation.publish import IdentifierError, check_public_texts
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, term_hash
from proposal import release_text
from score_repo import ScorePlace, build_scoring
from test_approved_moves_scored import (
    DEVIATION,
    MOVE,
    Caps,
    caps,
    change_plan,
    past,
    with_moves,
)
from test_check_cycles import plan_files, problems

__all__ = ["caps", "problems"]  # fixtures

FORMATS = json.loads(json.dumps(Config.published("v1").to_dict()["allowed_game_formats"]))
ACCENT = "h\u00e9ron cendr\u00e9"


def wide(text: str) -> str:
    """The text in full-width characters, which look the same to a reader."""
    return "".join(chr(ord(char) + 0xFEE0) for char in text)


def hidden_in(code: str) -> dict[str, str]:
    return {
        "plain": code,
        "full width": wide(code),
        "joiner": f"{code[:4]}\u200d{code[4:]}",
        "line end": code.replace("-", "\n"),
        "tab": code.replace("-", "\t"),
        "quote": code.replace("-", '"'),
        "backslash": code.replace("-", "\\"),
        "line end and a dash": code.replace("-", "-\n"),
    }


WAYS = list(hidden_in(""))


def to_text(text: str) -> dict[str, object]:
    """An approved move whose text is in the field to. This setting of the engine has texts."""
    formats = [*FORMATS, [text, 11]]
    return {"setting": "allowed_game_formats", "from": FORMATS, "to": formats, "reason": "Why."}


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


# A code or a term in from or to.


@pytest.mark.parametrize("way", WAYS)
def test_a_code_in_a_value_is_found_before_the_lock(
    way: str, place: Place, problems: Callable[..., list[str]]
) -> None:
    fields = with_moves(place, to_text(hidden_in("M-ABCD-0000-0101")[way]))
    [found] = problems(plan_files(place, **fields))
    assert "the approved move of allowed_game_formats holds text in the form of a code" in found
    git(place.repo, "switch", "-q", "main")
    with_plan(place, **fields)
    before = place.state()
    with pytest.raises(IdentifierError, match="approved move of allowed_game_formats.*of a code"):
        place.lock(1)
    assert place.state() == before


def test_an_ordinary_text_in_a_value_is_no_code(
    place: Place, problems: Callable[..., list[str]]
) -> None:
    fields = with_moves(place, to_text('A "new" \\ sch\u00f6ne'))
    assert problems(plan_files(place, **fields)) == []


def locked_by_older_code(place: Place, folder: Path, *moves: Mapping[str, object]) -> ScorePlace:
    """A cycle whose lock did not check what its approved moves say."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(lock, "check_reason", lambda *args: None)
        return build_scoring(place, folder, with_moves(place, *moves))


@pytest.mark.parametrize("way", WAYS)
def test_a_known_code_in_a_value_stops_the_score(
    way: str, lock_template: Place, tmp_path: Path, no_flush: None
) -> None:
    move = to_text(hidden_in(match_id(101))[way])
    place = locked_by_older_code(lock_template, tmp_path / "cycle", move)
    with pytest.raises(IdentifierError, match="move of allowed_game_formats: holds 1 code"):
        place.score()


@pytest.fixture
def listed(place: Place) -> Place:
    """The hash list has a term with accents too."""
    place.merge({HASH_LIST.as_posix(): f"{term_hash(TERM)}\n{term_hash(ACCENT)}\n"})
    # That clone belongs to this place. A copy of the place makes its own.
    shutil.rmtree(place.folder / "other")
    return place


SAYS_A_TERM = [
    to_text(ACCENT),
    to_text(ACCENT.upper()),
    to_text(TERM),
    to_text(TERM.replace(" ", "\n")),
    MOVE | {"reason": f"The {ACCENT}."},
    MOVE | {"reason": f"The {TERM}."},
]


@pytest.mark.parametrize("move", SAYS_A_TERM)
def test_a_forbidden_term_in_a_move_stops_the_lock(
    move: Mapping[str, object], listed: Place
) -> None:
    with_plan(listed, **with_moves(listed, move))
    before = listed.state()
    with pytest.raises(ForbiddenTermError, match=f"approved move of {move['setting']}"):
        listed.lock(1)
    assert listed.state() == before


@pytest.mark.parametrize("move", SAYS_A_TERM)
def test_a_forbidden_term_in_a_move_stops_the_score(
    move: Mapping[str, object], listed: Place, tmp_path: Path, no_flush: None
) -> None:
    place = locked_by_older_code(listed, tmp_path / "cycle", move)
    with pytest.raises(ForbiddenTermError, match=f"approved move of {move['setting']}"):
        place.score()


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("used", [True, False])
def test_the_check_of_the_finished_report_sees_a_value_too(
    way: str, used: bool, tmp_path: Path
) -> None:
    code = match_id(101)
    text = hidden_in(code)[way]
    move = CapMove("a", "no move", [], [text])
    approved = ApprovedMove("a", [], [text], "Why.")
    blocks = report_moves([move], []) if used else report_moves([], [approved])
    with pytest.raises(IdentifierError):
        check_public_texts(
            tmp_path, {"report.md": "\n\n".join(blocks)}, codes={code}, hashes={"0" * 64}
        )


# What the report says.


def test_an_approved_value_of_a_mapping_with_other_keys_is_not_called_unneeded() -> None:
    old, new = {"league": 0.9}, {"league": 0.5, "new": 1.0}
    moves = [CapMove("match_weights", "no move", old, new), CapMove("k_min", "10%", 1, 2)]
    league = ApprovedMove("match_weights[league]", 0.9, 0.5, "Why league.")
    other = ApprovedMove("match_weights_b[league]", 0.9, 0.5, "Why other.")
    approved = [league, other, ApprovedMove("k_min", 1, 2, "Why k.")]
    assert judge(moves, approved) == "broken"
    _, keys, inside, spare, others = report_moves(moves, approved)
    assert keys == (
        "The plan in the lock also approves these moves inside a mapping of the table. The "
        "candidate changed which keys that mapping has, and no approved move covers such a change:"
    )
    assert inside == "- `match_weights[league]`: 0.9 to 0.5. The reason in the plan: Why league."
    assert "did not need them" in spare
    assert others == "- `match_weights_b[league]`: 0.9 to 0.5. The reason in the plan: Why other."
    # Alone, nothing says that the candidate did not need it.
    assert "not need" not in "\n".join(report_moves(moves[:1], [league]))


def test_one_value_of_a_mapping_past_its_cap_says_nothing_of_the_keys() -> None:
    moves = [CapMove("match_weights[league]", "10%", 0.9, 0.5)]
    approved = [
        ApprovedMove("match_weights[league]", 0.9, 0.5, "Why."),
        ApprovedMove("match_weights[tournament]", 1.0, 0.5, "Spare."),
    ]
    text = "\n".join(report_moves(moves, approved))
    assert "which keys" not in text
    assert "did not need them:\n- `match_weights[tournament]`" in text


@pytest.mark.parametrize(
    ("start", "end", "words"),
    [
        (3.6, 3.9, "no, the approved move starts at another value: 3.5 to 4.0"),
        (3.6, 4.5, "no, the approved move starts at another value: 3.5 to 4.0"),
        (3.5, 4.5, "no, the plan approves only 3.5 to 4.0"),
        (3.5, 3.9, "yes, 3.5 to 4.0"),
    ],
)
def test_the_table_says_when_the_approved_move_starts_elsewhere(
    start: float, end: float, words: str
) -> None:
    [found] = report_moves([CapMove("a", "10%", start, end)], [ApprovedMove("a", 3.5, 4.0, "Why.")])
    assert found.splitlines()[-1] == f"| `a` | 10% | {start} to {end} | {words} | Why. |"


# A deviation on another release than the locked one.


@pytest.fixture
def cycle(lock_template: Place, tmp_path: Path, no_flush: None) -> ScorePlace:
    found = build_scoring(lock_template, tmp_path / "cycle", with_moves(lock_template, MOVE))
    found.fail_locked()
    return found


def move_release(place: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Stand on a commit with another release, which the installed engine is then taken for."""
    engine = score_sources.read_running(place.repo, "HEAD").engine
    new = replace(engine.release, engine_version="9.0.0")
    (place.repo / "release.json").write_text(release_text(new))
    git(place.repo, "commit", "-qam", "Move the release")
    record = replace(engine, release=new)
    monkeypatch.setattr(score_sources, "check_engine_against", lambda *args: record)
    return asdict(new)


def test_a_refused_start_names_the_release_that_was_read(
    cycle: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    built_on = move_release(cycle, monkeypatch)
    plan = json.loads((cycle.repo / "cycles/01/cycle.json").read_text())
    candidate = plan["candidate"] | {"built_on": built_on}
    for move, words in (
        (MOVE | {"from": 3.4}, "default_rating is 3.5 in the release that runs, 9.0.0"),
        (MOVE | {"setting": "nothing"}, "the release that runs, 9.0.0 .v1. has no single value"),
    ):
        change_plan(cycle, candidate=candidate, approved_moves=[move])
        before = cycle.state()
        with pytest.raises(ScoreError, match=words) as error:
            cycle.score(deviation="Another release.")
        assert "locked release" not in str(error.value)
        assert cycle.state() == before


def test_the_moves_of_a_plan_for_another_release_do_not_stop_a_deviation(
    cycle: ScorePlace, caps: Caps
) -> None:
    """They start at the values of that release, and the list of the lock is what counts."""
    caps(past(3.6))
    plan = json.loads((cycle.repo / "cycles/01/cycle.json").read_text())
    old = plan["candidate"]["built_on"] | {"engine_version": "0.9.0"}
    change_plan(
        cycle,
        candidate=plan["candidate"] | {"built_on": old},
        approved_moves=[MOVE | {"from": 3.4}],
    )
    text = cycle.report(cycle.score(deviation="An older plan.").commit, folder=DEVIATION)
    assert "| yes, 3.5 to 3.6 |" in part(text, "Change caps")
    assert BROKE_CAPS not in text
