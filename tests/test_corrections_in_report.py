# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every correction of a lock record is a reported deviation (METHOD.md, section 14).

A report lists those of its own cycle's lock and of all earlier ones. A reason that may
not be public any more is replaced by the name of its file, and never stops a score.
"""

import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import git
from lock_repo import TERM, FakeClock, Place, at, copy_place
from notes_repo import deviations_part, items
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import ReportedCorrection
from open_evaluation.terms import HASH_LIST, term_hash
from open_evaluation.window import Stop
from relock_repo import DIGEST, build_wrong, correct, release_template, wrong_locks, wrong_template
from report_data import LOCK_RECORD, deviation, result_of
from score_repo import (
    BRANCH,
    CANCELLED,
    HISTORY,
    LATER,
    SECOND_LOCK,
    STOP,
    WINDOW,
    ScorePlace,
    add_third_lock,
    copy_scoring,
)
from test_corrected_cycles import score_unchecked
from test_cycle_report import HOSTILE, headings, part, report, shape
from test_cycle_wording import AS_THE_RESULT

__all__ = ["release_template", "wrong_template"]  # fixtures

CHANGES = "Changes since the previous cycle"
FIRST = ReportedCorrection(
    cycle=1,
    number=1,
    corrected_at=datetime(2027, 3, 18, 17, 5, 9, tzinfo=UTC),
    changed=("method_sha256", "locked_release.installed_files_sha256"),
    first_score="not_started",
    reason="The digest was of another folder.",
)
BEFORE = (
    "It was made before any locked score run of that cycle started. It changed nothing that was "
    "tested and nothing that a number depends on."
)
STARTED = (
    "It was made after a locked score run of that cycle had started and while no locked result of "
    "that cycle was public. It changed nothing that was tested and nothing that a number depends "
    "on, and it makes no new result."
)
PUBLIC = (
    "It was made after the locked result of that cycle was public. It makes no new result, and "
    "the published result stands."
)
UNREAD = (
    "Corrections of the lock record of an earlier cycle that this run could not use, because that "
    "lock and its corrections are not one right chain: {tags}. Where this report compares with "
    "such a lock, it goes by the original record"
)
UNTAGGED = (
    "The private records hold a correction of the lock record of cycle 01 that origin does not "
    "have. It was not used. Where this report compares with that lock, it goes by the original "
    "record"
)


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def with_corrections(result: CycleResult, **changes: object) -> CycleResult:
    return replace(result, deviations=replace(result.deviations, **changes))


def found_items(result: CycleResult) -> list[str]:
    return items(part(report(result), "Deviations"))


# The words.


@pytest.mark.parametrize(
    ("first_score", "words"), [("not_started", BEFORE), ("started", STARTED), ("public", PUBLIC)]
)
def test_a_correction_is_told_in_full(result: CycleResult, first_score: str, words: str) -> None:
    given = replace(FIRST, first_score=first_score)
    assert found_items(with_corrections(result, corrections=(given,))) == [
        "Correction 1 of the lock record of cycle 01, made at 2027-03-18 17:05 UTC (the tag "
        "`cycle-01-lock-r1`). It changed these values: `method_sha256`, "
        f"`locked_release.installed_files_sha256`. {words} Reason: The digest was of another "
        "folder."
    ]


def test_a_reason_that_is_left_out_gives_the_file(result: CycleResult) -> None:
    given = replace(FIRST, cycle=2, number=3, changed=("rule",), reason=None)
    assert found_items(with_corrections(result, corrections=(given,))) == [
        "Correction 3 of the lock record of cycle 02, made at 2027-03-18 17:05 UTC (the tag "
        f"`cycle-02-lock-r3`). It changed these values: `rule`. {BEFORE} Its reason is in the "
        "file `cycles/02/lock-r3.md` of that tag"
    ]


def test_each_correction_is_an_item_of_its_own(result: CycleResult) -> None:
    given = (FIRST, replace(FIRST, number=2), replace(FIRST, cycle=2))
    found = found_items(with_corrections(result, corrections=given))
    assert [one.split(",")[0] for one in found] == [
        "Correction 1 of the lock record of cycle 01",
        "Correction 2 of the lock record of cycle 01",
        "Correction 1 of the lock record of cycle 02",
    ]


def test_corrections_are_looked_for(result: CycleResult) -> None:
    name = "corrections of a lock record"
    looked_for = part(report(result), "Deviations").split("Looked for: ")[1].split("\n")[0]
    assert name in looked_for
    for changes in (
        {"corrections": (FIRST,)},
        {"unread_corrections": ("cycle-01-lock-r1",)},
        {"untagged_corrections": (1,)},
    ):
        text = part(report(with_corrections(result, **changes)), "Deviations")
        assert "Looked for and not found: missed Monday counts" in text
        assert name not in text
        assert "No deviation was found" not in text


def test_a_correction_that_was_not_used_is_named_by_its_tag(result: CycleResult) -> None:
    tags = ("cycle-01-lock-r1", "cycle-02-lock-r1")
    assert found_items(with_corrections(result, unread_corrections=tags)) == [
        UNREAD.format(tags="`cycle-01-lock-r1`, `cycle-02-lock-r1`")
    ]


def test_a_correction_that_origin_does_not_have_is_told_without_a_tag(result: CycleResult) -> None:
    text = report(with_corrections(result, untagged_corrections=(1,)))
    assert items(part(text, "Deviations")) == [UNTAGGED]
    assert "lock-r" not in text


def test_a_deviation_run_does_not_speak_as_the_result(result: CycleResult) -> None:
    given = tuple(replace(FIRST, first_score=one) for one in ("not_started", "started", "public"))
    text = report(deviation(with_corrections(result, corrections=given)))
    for words in AS_THE_RESULT:
        assert re.search(words, text) is None


def test_hostile_text_cannot_change_the_document(result: CycleResult) -> None:
    plain, hostile = (
        report(with_corrections(result, corrections=(replace(FIRST, reason=one),)))
        for one in ("Plain.", HOSTILE)
    )
    assert shape(hostile) == shape(plain)
    assert headings(hostile) == headings(plain)
    assert "\\#\\# Passed" in hostile
    assert "https://example" not in hostile


# git allows each of these in the name of a tag.
@pytest.mark.parametrize("end", ["`b`<b>", "|x|", "\u2028#", "é"])
def test_the_name_of_a_tag_cannot_change_the_document(result: CycleResult, end: str) -> None:
    lock = replace(LOCK_RECORD, cycle=2)
    texts = []
    for tag in ("cycle-01-lock-r1", f"cycle-01-lock-{end}"):
        run = with_corrections(result, unread_corrections=(tag,))
        run = replace(run, lock=lock, previous_lock=LOCK_RECORD, previous_corrected=(tag,))
        texts.append(report(run))
    assert shape(texts[1]) == shape(texts[0])
    assert "<b>" not in texts[1].replace("\\<b\\>", "")


# The comparison with the previous lock.


def changes_text(result: CycleResult, **changes: object) -> str:
    second = replace(LOCK_RECORD, cycle=2)
    run = replace(result, lock=second, previous_lock=LOCK_RECORD)
    return part(report(with_corrections(run, **changes)), CHANGES)


def test_the_comparison_with_a_corrected_lock_says_so(result: CycleResult) -> None:
    given = (FIRST, replace(FIRST, number=2), replace(FIRST, cycle=2))
    assert (
        "\n\nThe lock of cycle 01 was corrected (`cycle-01-lock-r1`, `cycle-01-lock-r2`). The "
        "comparison here is with the corrected record.\n\n"
    ) in changes_text(result, corrections=given)


def test_the_comparison_past_a_private_correction_says_so(result: CycleResult) -> None:
    assert (
        "\n\nThe private records hold a correction of the lock of cycle 01 that origin does not "
        "have. The comparison here is with the original record, `cycle-01-lock`.\n\n"
    ) in changes_text(result, untagged_corrections=(1,))


def test_other_corrections_are_not_in_the_comparison(result: CycleResult) -> None:
    """Those of this cycle's own lock, and of the cycles before the previous one."""
    text = changes_text(result, corrections=(replace(FIRST, cycle=2),))
    assert "correct" not in text
    third, second = (replace(LOCK_RECORD, cycle=cycle) for cycle in (3, 2))
    run = with_corrections(result, corrections=(FIRST,), untagged_corrections=(1,))
    text = part(report(replace(run, lock=third, previous_lock=second)), CHANGES)
    assert "correct" not in text


# Whole runs.


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(wrong_template, tmp_path)


def reported(place: ScorePlace, commit: str, cycle: int) -> list[str]:
    text = deviations_part(place.report(commit, folder=f"cycles/0{cycle}"))
    return [one for one in items(text) if "orrection" in one]


def test_two_reports_list_the_corrections_of_their_own_and_earlier_locks(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place = build_wrong(release_template, tmp_path, {1: DIGEST, 2: DIGEST})
    correct(place, reason="The first reason.")
    place.to_tag(2)
    correct(place, 2, reason="The second reason.")
    place.to_tag(1)
    first = reported(place, place.score().commit, 1)
    one = (
        "Correction 1 of the lock record of cycle 01, made at 2027-03-18 17:05 UTC (the tag "
        "`cycle-01-lock-r1`). It changed these values: `locked_release.installed_files_sha256`. "
        f"{BEFORE} Reason: The first reason."
    )
    assert first == [one]
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    commit = place.score(2, clock=FakeClock(LATER)).commit
    assert reported(place, commit, 2) == [
        one,
        "Correction 1 of the lock record of cycle 02, made at 2027-03-18 17:05 UTC (the tag "
        "`cycle-02-lock-r1`). It changed these values: `locked_release.installed_files_sha256`. "
        f"{BEFORE} Reason: The second reason.",
    ]
    text = part(place.report(commit, folder="cycles/02"), CHANGES)
    assert "The comparison here is with the corrected record." in text


def test_a_correction_after_the_result_is_in_the_next_report(wrong: ScorePlace) -> None:
    score_unchecked(wrong)
    git(wrong.repo, "push", "-q", "origin", BRANCH)
    correct(wrong)
    add_third_lock(wrong)
    [item] = reported(wrong, wrong.score(2, clock=FakeClock(LATER)).commit, 2)
    assert PUBLIC in item


@pytest.mark.parametrize("private", [True, False])
def test_a_correction_that_only_one_side_has_is_told(private: bool, wrong: ScorePlace) -> None:
    correct(wrong)
    wrong.score()
    git(wrong.repo, "push", "-q", "origin", BRANCH)
    if private:
        git(wrong.origin, "update-ref", "-d", "refs/tags/cycle-01-lock-r1")
    else:
        (wrong.records / "corrections/cycle-01/r1.json").unlink()
    add_third_lock(wrong)
    text = wrong.report(wrong.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    found = [one for one in items(deviations_part(text)) if "orrection" in one]
    assert found == [UNTAGGED if private else UNREAD.format(tags="`cycle-01-lock-r1`")]
    assert ("lock-r1" in text) is not private
    assert "original record" in part(text, CHANGES)


def test_a_term_of_a_later_hash_list_leaves_the_reason_out(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    """The list of the first lock allows the words, and that of the second forbids them."""
    copy_place(release_template, tmp_path)
    place = ScorePlace(tmp_path)
    reason = "The digest was of the green heron folder."
    with wrong_locks({1: DIGEST}):
        place.write_data(*HISTORY, CANCELLED)
        place.lock(1)
    place.merge_lock(1)
    place.to_tag(1)
    correct(place, reason=reason)
    place.to_main()
    hashes = f"{term_hash(TERM)}\n{term_hash('green heron')}\n"
    place.merge({HASH_LIST.as_posix(): hashes})
    place.write_data(*HISTORY, CANCELLED, *WINDOW)
    place.write_run(SECOND_LOCK, Stop(STOP, True, SECOND_LOCK, "a" * 12))
    place.lock(2, FakeClock(at(SECOND_LOCK)))
    place.merge_lock(2)
    place.write_export()
    place.to_tag(1)
    [item] = reported(place, place.score().commit, 1)
    assert item.endswith(f"Reason: {reason}")
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    [item] = reported(place, place.score(2, clock=FakeClock(LATER)).commit, 2)
    assert item.endswith("Its reason is in the file `cycles/01/lock-r1.md` of that tag")


def test_a_code_of_a_later_export_leaves_the_reason_out(wrong: ScorePlace) -> None:
    """The word has not the form of a code, so relock could not know it for one."""
    correct(wrong, reason="The digest was of the folder sinventedapp2.")
    row = WINDOW[-1] | {"submitter": "S-invented-app-2"}
    wrong.write_export((*HISTORY, *WINDOW[:-1], row))
    [item] = reported(wrong, wrong.score().commit, 1)
    assert item.endswith("Its reason is in the file `cycles/01/lock-r1.md` of that tag")
