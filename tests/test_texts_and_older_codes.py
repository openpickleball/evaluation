# SPDX-License-Identifier: AGPL-3.0-or-later
"""A code of an older cycle stops a text that can be reworded, and never one that is fixed."""

import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import PLAN, ended
from lock_repo import FakeClock, Place
from notes_repo import OFF, monitor, note
from open_evaluation import score as score_module
from open_evaluation.dataset import InputError
from open_evaluation.publish import IdentifierError
from open_evaluation.score import ScoreError
from relock_repo import correct, release_template, wrong_template
from score_repo import (
    AFTER,
    BRANCH,
    HISTORY,
    LATE,
    LATER,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
    build_scoring,
    copy_scoring,
)
from test_ended_cycles_scored import REASON
from test_older_windows import THIRD_EXPORT
from test_score_deviation import change_method
from test_windows_after_ended_cycles import lock_the_fourth

__all__ = ["release_template", "wrong_template"]  # fixtures

FULL = (*HISTORY, LATE, *WINDOW, *AFTER)
# Squashed, the code of this club is two words that anybody can write.
WORDS, WITH_WORDS = "that character", (*FULL, after_the_stop(700) | {"club": "C-HARA-CTER"})
HIDDEN, WITH_CLUB = "cwxyzqrst", (*FULL, after_the_stop(700) | {"club": "C-WXYZ-QRST"})
SECOND_BRANCH = "refs/heads/score/cycle-02"
Build = Callable[..., ScorePlace]


@pytest.fixture
def build(lock_template: Place, tmp_path: Path, no_flush: None) -> Build:
    return lambda **options: build_scoring(lock_template, tmp_path, **options)


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    """The lock record of cycle 1 has a wrong hash."""
    return copy_scoring(wrong_template, tmp_path)


def score_first(place: ScorePlace) -> None:
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)


def look_at_first_again(place: ScorePlace, rows: tuple[dict[str, str], ...]) -> None:
    """Run a deviation of cycle 1 on these rows, and come back to cycle 2 and its export."""
    files = {path: path.read_bytes() for path in place.data.iterdir() if path.is_file()}
    place.to_tag(1)
    place.write_export(rows)
    place.score(deviation="Try it.")
    place.to_tag(2)
    for path, data in files.items():
        path.write_bytes(data)


def second_report(place: ScorePlace, **options: object) -> str:
    scored = place.score(2, clock=FakeClock(LATER), **options)
    folder = "cycles/02/deviation-1" if "deviation" in options else "cycles/02"
    return place.report(scored.commit, folder=folder)


def third_report(place: ScorePlace) -> str:
    git(place.repo, "push", "-q", "origin", SECOND_BRANCH)
    lock_the_fourth(place)
    scored = place.score(3, clock=FakeClock(THIRD_EXPORT))
    return place.report(scored.commit, folder="cycles/03")


# Texts that nobody can change any more.


@pytest.mark.parametrize("which", ["the plan", "the late lock"])
def test_a_fixed_reason_with_an_older_code_stops_nothing(which: str, build: Build) -> None:
    reason = f"Nothing of {WORDS} is ready."
    plan = json.dumps(PLAN | {"cycle": 2, "reason": reason})
    files = {"cycles/02/plan.md": "Ours.\n", "cycles/02/cycle.json": plan}
    options = {"between": files} if which == "the plan" else {"late_reason": reason}
    place = build(**options)
    score_first(place)
    place.write_export(WITH_WORDS)
    place.score(deviation="Try it.")
    add_third_lock(place)
    text = second_report(place)
    assert "# Cycle 02" in text
    assert (WORDS in text) == (which == "the late lock")


def test_the_reason_of_a_logged_run_does_not_stop_a_repeat(scoring: ScorePlace) -> None:
    score_first(scoring)
    add_third_lock(scoring)
    scoring.fail_locked(2, clock=FakeClock(LATER))
    change_method(scoring)
    second_report(scoring, deviation=f"A fault of {WORDS} is fixed.")
    look_at_first_again(scoring, WITH_WORDS)
    assert f"A fault of {WORDS} is fixed" in second_report(scoring)


def test_a_public_result_can_be_finished(scoring: ScorePlace) -> None:
    scoring.merge(ended(1, f"A fault of {WORDS} stops it."), pull=False)
    scoring.write_export(FULL)
    scored = scoring.score(deviation="Try it.")
    folder = "cycles/01/deviation-1"
    scoring.merge({f"{folder}/report.md": scoring.report(scored.commit, folder=folder)}, pull=False)
    add_third_lock(scoring)

    def stop(*args: object, **given: object) -> None:
        raise OSError("the disk is full")

    with pytest.MonkeyPatch.context() as patch, pytest.raises(ScoreError, match="disk is full"):
        patch.setattr(score_module, "_commit_report", stop)
        second_report(scoring)
    look_at_first_again(scoring, WITH_WORDS)
    assert WORDS in second_report(scoring)


def test_a_damaged_export_of_an_older_run_does_not_stop_an_ordinary_score(
    scoring: ScorePlace,
) -> None:
    score_first(scoring)
    scoring.write_export(WITH_CLUB)
    scoring.score(deviation="Try it.")
    last = list(scoring.runs().values())[-1]
    add_third_lock(scoring)
    (scoring.store.export_folder(last.data_version) / "matches.csv").write_bytes(b"damaged")
    assert "# Cycle 02" in second_report(scoring)


# Texts that can still be reworded or left out.


def test_the_reason_of_a_new_deviation_cannot_hold_the_code_of_an_older_cycle(
    scoring: ScorePlace,
) -> None:
    scoring.write_export(WITH_CLUB)
    score_first(scoring)
    add_third_lock(scoring)
    second_report(scoring)
    third_report(scoring)
    before = scoring.runs(3)
    with pytest.raises(IdentifierError, match="the reason of this run"):
        scoring.score(
            3,
            clock=FakeClock(THIRD_EXPORT + timedelta(hours=1)),
            deviation=f"Those of {HIDDEN} looked odd.",
        )
    assert scoring.runs(3) == before


def test_a_finding_with_the_code_of_an_ended_cycle_is_in_no_report(scoring: ScorePlace) -> None:
    monitor(scoring, OFF)
    note(scoring, "alarm", f"Club {HIDDEN} played with another scoring.", checkpoint=100)
    # The only run of cycle 1 was refused, because its code could not read the export.
    club = {"club": "C-WXYZ-QRST"}
    scoring.write_export((*HISTORY, WINDOW[0] | {"games": "x"} | club))
    with pytest.raises(InputError):
        scoring.score()
    scoring.merge(ended(1, REASON), pull=False)
    add_third_lock(scoring)
    said = "What the investigation found: a text is recorded that this report cannot show"
    for text in (second_report(scoring), third_report(scoring)):
        assert HIDDEN not in text
        assert said in text


def test_the_reason_of_a_correction_with_such_a_code_is_in_no_report(
    wrong: ScorePlace,
) -> None:
    correct(wrong, reason=f"The hash was that of {HIDDEN}.")
    score_first(wrong)
    wrong.write_export(WITH_CLUB)
    wrong.score(deviation="Try it.")
    add_third_lock(wrong)
    for text in (second_report(wrong), third_report(wrong)):
        assert HIDDEN not in text
        assert "Its reason is in the file `cycles/01/lock-r1.md` of that tag" in text
