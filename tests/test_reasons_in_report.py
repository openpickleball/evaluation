# SPDX-License-Identifier: AGPL-3.0-or-later
"""The recorded reasons in a report, and what score says when one is missing.

METHOD.md, section 14, has each deviation reported with its reason, and section 12 has
each alarm reported with what the investigation found.
"""

import shlex
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from lock_repo import TERM, FakeClock
from notes_repo import (
    LAST,
    OFF,
    QUIET,
    add_early_count,
    deviations_part,
    items,
    miss_mondays,
    monitor,
    note,
)
from open_evaluation import OpenEvalError, score
from open_evaluation.cli import main
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import Deviations, MondayReason, Reasons, find_deviations
from open_evaluation.note_subjects import NoteSubject
from open_evaluation.notes import Note
from open_evaluation.publish import IdentifierError
from open_evaluation.score import Scored, SubmittersListed
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import ForbiddenTermError
from report_data import COUNTS, DUE, LOCK_RECORD, result_of
from score_repo import DUE as EXPORT_DUE
from score_repo import FEW, NOW, WINDOW, ScorePlace, in_time, no_index
from score_repo import HISTORY as ROWS
from test_cycle_report import HOSTILE, headings, part, report, shape
from test_score_deviation import change_method

MONDAYS = (date(2027, 3, 15), date(2027, 3, 22), date(2027, 3, 29))
MISSED = date(2027, 3, 8)
LATE_BY = timedelta(minutes=95)


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def given_note(about: str, text: str, *dates: date) -> Note:
    return Note(1, datetime(2027, 4, 1, tzinfo=UTC), about, dates, None, text)


def found(*notes: Note, **changes: object) -> Deviations:
    """The deviations of a cycle that missed three Mondays, its export time and a daily run."""
    late = replace(COUNTS, exported_at=DUE + LATE_BY, expiry_runs=COUNTS.expiry_runs[1:])
    fields = {
        "lock": LOCK_RECORD,
        "counts": late,
        "export_due": DUE,
        "missed_mondays": MONDAYS,
        "history_added": 0,
        "history_removed": 0,
        "previous_window": None,
        "other_runs": (),
        "notes": notes,
    }
    return find_deviations(**fields | changes)


# Which reasons are in force.


def test_the_last_note_on_each_thing_is_its_reason() -> None:
    reasons = found(
        given_note("missed-monday", "Ill.", *MONDAYS),
        given_note("late-export", "Slow."),
        given_note("missed-monday", "The machine was off.", MONDAYS[1]),
        given_note("missed-expiry", "A new release."),
        given_note("late-export", "Very slow."),
    ).reasons
    assert reasons == Reasons(
        missed_mondays=(
            MondayReason((MONDAYS[0], MONDAYS[2]), "Ill."),
            MondayReason((MONDAYS[1],), "The machine was off."),
        ),
        late_export="Very slow.",
        missed_expiry="A new release.",
    )


def test_a_reason_for_what_did_not_happen_is_left_out() -> None:
    notes = (
        given_note("missed-monday", "Ill.", MONDAYS[0]),
        given_note("late-export", "Slow."),
        given_note("missed-expiry", "A new release."),
    )
    assert found(*notes, counts=COUNTS, missed_mondays=()).reasons == Reasons()


# The words.


def reasons_of(result: CycleResult, *notes: Note) -> list[str]:
    deviations = found(*notes)
    return items(part(report(replace(result, deviations=deviations)), "Deviations"))


START = (
    "Missed Monday counts: 3 (2027-03-15, 2027-03-22, 2027-03-29). The next scheduled count "
    "applied."
)


def test_without_a_note_each_item_says_that_there_is_no_reason(result: CycleResult) -> None:
    shown = reasons_of(result)
    assert shown[0] == f"{START} No reason is recorded"
    assert len(shown) == 3
    assert all(one.endswith(". No reason is recorded") for one in shown)


def test_one_reason_for_all_mondays(result: CycleResult) -> None:
    shown = reasons_of(result, given_note("missed-monday", "The machine was off", *MONDAYS))
    assert shown[0] == f"{START} Reason: The machine was off"


@pytest.mark.parametrize("end", ["", "."])
def test_mondays_with_other_reasons_and_with_none(result: CycleResult, end: str) -> None:
    shown = reasons_of(
        result,
        given_note("missed-monday", f"Ill{end}", MONDAYS[1]),
        given_note("missed-monday", f"The machine was off{end}", MONDAYS[0]),
    )
    assert shown[0] == (
        f"{START} Reason for 2027-03-15: The machine was off. Reason for 2027-03-22: Ill. No "
        "reason is recorded for 2027-03-29"
    )


def test_the_reasons_of_the_export_and_of_the_daily_job(result: CycleResult) -> None:
    notes = given_note("late-export", "Slow."), given_note("missed-expiry", "A new release.")
    _, late, expiry = reasons_of(result, *notes)
    assert late.startswith("Late export: it was due at")
    assert late.endswith(" UTC. Reason: Slow.")
    assert expiry.startswith("The daily job")
    assert expiry.endswith("would have settled: 0. Reason: A new release.")


def test_hostile_reasons_cannot_change_the_document(result: CycleResult) -> None:
    def text(words: str) -> str:
        reasons = Reasons((MondayReason(MONDAYS[:2], words),), words, words)
        return report(replace(result, deviations=replace(found(), reasons=reasons)))

    plain, hostile = text("Plain."), text(HOSTILE)
    assert shape(hostile) == shape(plain)
    assert headings(hostile) == headings(plain)
    assert hostile.count("\\#\\# Passed") == 3
    assert "https://example" not in hostile


# Whole runs.


def late(place: ScorePlace) -> None:
    """The cycle missed a Monday and a daily run, and its export came late."""
    miss_mondays(place, MISSED)
    exported = EXPORT_DUE + LATE_BY
    runs = [(exported.replace(hour=3, minute=30)).isoformat()]
    place.write_export(exported_at=exported, expiry_runs=runs, overdue_window_matches=2)


CLOCK = NOW + timedelta(hours=2)
ALL_MISSING = (
    NoteSubject("missed-monday", (MISSED,)),
    NoteSubject("late-export"),
    NoteSubject("missed-expiry"),
)


def clock() -> FakeClock:
    return FakeClock(CLOCK)


def look(place: ScorePlace, **options: object) -> SubmittersListed:
    done = place.score(submitter_check=None, clock=clock(), **options)
    assert isinstance(done, SubmittersListed)
    return done


def test_the_look_and_the_score_name_the_same_missing_reasons(scoring: ScorePlace) -> None:
    late(scoring)
    assert look(scoring).missing_notes == ALL_MISSING
    scored = scoring.score(clock=clock())
    assert isinstance(scored, Scored)
    assert scored.missing_notes == ALL_MISSING
    text = deviations_part(scoring.report(scored.commit))
    assert text.count("No reason is recorded") == 3


def test_a_deviation_names_what_its_report_lacks(scoring: ScorePlace) -> None:
    late(scoring)
    scoring.score(clock=clock())
    note(scoring, "late-export", "The disk was full.")
    scored = scoring.score(clock=clock(), deviation="Again.")
    assert scored.record is None
    assert scored.missing_notes == (ALL_MISSING[0], ALL_MISSING[2])


def test_recorded_reasons_reach_the_report_and_are_not_missed(scoring: ScorePlace) -> None:
    late(scoring)
    note(scoring, "missed-monday", "The machine was off.", dates=(MISSED,))
    note(scoring, "late-export", "The disk was full.")
    note(scoring, "missed-expiry", "A new release.")
    assert look(scoring).missing_notes == ()
    scored = scoring.score(clock=clock())
    assert scored.missing_notes == ()
    text = deviations_part(scoring.report(scored.commit))
    for reason in ("The machine was off.", "The disk was full.", "A new release."):
        assert f"Reason: {reason}" in text
    assert "No reason is recorded" not in text


def test_each_missed_monday_is_named_on_its_own(scoring: ScorePlace) -> None:
    other = MISSED - timedelta(days=7)
    miss_mondays(scoring, other, MISSED)
    assert scoring.score(submitter_check=None).missing_notes == (
        NoteSubject("missed-monday", (other,)),
        NoteSubject("missed-monday", (MISSED,)),
    )


# What the command prints.


def command(
    place: ScorePlace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *options: str,
) -> list[str]:
    """The lines of open-eval score, with a clock that no option can give."""
    real = score.run_score
    fixed = {"clock": clock(), "index": no_index, "resamples": FEW, "lock_times": in_time}
    place.assert_local()
    capsys.readouterr()
    with monkeypatch.context() as patch:
        patch.setattr(score, "run_score", lambda *args, **given: real(*args, **given, **fixed))
        folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
        assert main(["score", *map(str, folders), "--cycle", "1", *options]) == 0
    return capsys.readouterr().out.splitlines()


def test_the_printed_commands_record_what_is_missing(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    late(scoring)
    monitor(scoring, OFF)
    lines = command(scoring, monkeypatch, capsys)
    assert "Then run the same command again" in lines[-1]
    named = [line for line in lines if "open-eval note" in line]
    start = f"open-eval note --records {scoring.records} --repo {scoring.repo} --cycle 1 --about "
    before = "Record it before the score, so that the report can give it: "
    assert named == [
        f"No reason is recorded for the missed Monday 2027-03-08. {before}{start}missed-monday "
        "--date 2027-03-08 --text TEXT",
        f"No reason is recorded for the late export. {before}{start}late-export --text TEXT",
        "No reason is recorded for the missed runs of the daily expiry job. "
        f"{before}{start}missed-expiry --text TEXT",
        "No finding is recorded for the alarm of checkpoint 100. score is refused until there is "
        f"one: {start}alarm --checkpoint 100 --text TEXT",
    ]
    for line in named:
        words = shlex.split(line.split(": ", 1)[1])
        assert main([*words[1:-1], "The machine was off."]) == 0
    lines = command(scoring, monkeypatch, capsys)
    assert not [line for line in lines if "open-eval note" in line]


def test_a_score_names_what_its_report_lacks(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    late(scoring)
    command(scoring, monkeypatch, capsys)
    lines = command(scoring, monkeypatch, capsys, "--submitter-check", "found")
    named = [line for line in lines if "open-eval note" in line]
    assert len(named) == 3
    assert named[1] == (
        "The report says that no reason is recorded for the late export. Only a report that is "
        f"made after a note can give one: open-eval note --records {scoring.records} --repo "
        f"{scoring.repo} --cycle 1 --about late-export --text TEXT"
    )
    assert [line.split(": ")[0] for line in lines[-3:]] == [
        "read",
        "push",
        "open the pull request",
    ]


def test_a_folder_with_a_space_is_quoted(scoring: ScorePlace) -> None:
    folder = scoring.folder / "a b"
    text = NoteSubject("late-export").command(folder / "repo", folder / "records", 12)
    assert shlex.split(text) == [
        *("open-eval", "note", "--records", str(folder / "records")),
        *("--repo", str(folder / "repo"), "--cycle", "12"),
        *("--about", "late-export", "--text", "TEXT"),
    ]


def test_the_look_names_the_counts_that_monitor_can_still_do(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    add_early_count(scoring)

    def named() -> list[str]:
        lines = command(scoring, monkeypatch, capsys)
        return [line for line in lines if "open-eval monitor" in line]

    start, end = (
        "Counts of the cycle that are not monitored yet: ",
        ". Monitor them before the score, because the report says which counts were: open-eval "
        f"monitor --records {scoring.records}",
    )
    assert named() == [f"{start}2027-03-08, 2027-03-15{end}"]
    monitor(scoring)
    assert named() == [f"{start}2027-03-15{end}"]
    monitor(scoring)
    assert named() == []


def test_a_look_after_a_report_names_no_count(scoring: ScorePlace) -> None:
    """monitor leaves a cycle alone once a run has written its report."""
    assert scoring.score(submitter_check=None).to_monitor == (LAST,)
    scoring.score()
    assert scoring.score(submitter_check=None, deviation="Again.").to_monitor == ()


# An alarm without a finding.


def test_an_alarm_without_a_finding_refuses_the_score_and_not_the_look(
    scoring: ScorePlace,
) -> None:
    monitor(scoring, OFF, QUIET)
    listed = scoring.score(submitter_check=None)
    assert listed.missing_notes == (NoteSubject("alarm", checkpoint=100),)
    before = scoring.state()
    with pytest.raises(ScoreError) as error:
        scoring.score()
    assert str(error.value) == (
        "the alarm of checkpoint 100 of cycle 1 went off, and no finding is recorded. The report "
        "has to say what the investigation found (METHOD.md, section 12), so nothing was scored. "
        "Record it, then run score again: open-eval note --records "
        f"{scoring.records} --repo {scoring.repo} --cycle 1 --about alarm --checkpoint 100 "
        "--text TEXT"
    )
    assert scoring.state() == before
    note(scoring, "alarm", "It was chance.", checkpoint=100)
    text = deviations_part(scoring.report(scoring.score().commit))
    assert "What the investigation found: It was chance." in text


def test_an_alarm_without_a_finding_refuses_a_deviation_too(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    monitor(scoring, OFF)
    change_method(scoring)
    scoring.score(submitter_check=None, deviation="Why.")
    before = scoring.state()
    with pytest.raises(ScoreError, match="alarm of checkpoint 100 of cycle 1 went off"):
        scoring.score(deviation="Why.")
    assert scoring.state() == before
    note(scoring, "alarm", "It was chance.", checkpoint=100)
    scored = scoring.score(deviation="Why.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    assert "What the investigation found: It was chance." in deviations_part(text)


def test_the_refusal_of_an_alarm_comes_before_that_of_the_export(scoring: ScorePlace) -> None:
    """A refused export is logged, and nothing may be logged before the finding."""
    monitor(scoring, OFF)
    scoring.look()
    scoring.write_export(format=2)
    before = scoring.state()
    with pytest.raises(ScoreError, match="alarm of checkpoint 100"):
        score.run_score(
            scoring.repo,
            scoring.data,
            scoring.records,
            1,
            submitter_check="found",
            clock=FakeClock(NOW),
            index=no_index,
            resamples=FEW,
            lock_times=in_time,
        )
    assert scoring.state() == before


# A note whose text no report may show any more.


@pytest.mark.parametrize("submitter_check", [None, "nothing-found"])
@pytest.mark.parametrize(
    ("about", "options", "words", "end"),
    [
        (
            "missed-monday",
            {"dates": (MISSED,)},
            "the missed Monday 2027-03-08",
            "missed-monday --date 2027-03-08",
        ),
        ("late-export", {}, "the late export", "late-export"),
        ("missed-expiry", {}, "the missed runs of the daily expiry job", "missed-expiry"),
        ("alarm", {"checkpoint": 100}, "the alarm of checkpoint 100", "alarm --checkpoint 100"),
    ],
    ids=lambda one: one if isinstance(one, str) and " " not in one else "",
)
def test_a_note_with_a_term_is_refused_before_anything_is_computed(
    about: str,
    options: dict[str, object],
    words: str,
    end: str,
    submitter_check: str | None,
    scoring: ScorePlace,
) -> None:
    late(scoring)
    monitor(scoring, OFF)
    note(scoring, "alarm", "It was chance.", checkpoint=100)
    look(scoring)
    note(scoring, about, f"The {TERM} was closed.", **options)
    before = scoring.state()
    with pytest.raises(ForbiddenTermError) as error:
        scoring.score(submitter_check=submitter_check, clock=clock())
    assert str(error.value) == (
        f"the note on {words}: forbidden term on line 1. A later note on the same thing counts "
        f"instead of it: open-eval note --records {scoring.records} --repo {scoring.repo} "
        f"--cycle 1 --about {end} --text TEXT"
    )
    assert scoring.state() == before
    note(scoring, about, "The road was closed.", **options)
    text = deviations_part(scoring.report(scoring.score(clock=clock()).commit))
    assert "The road was closed." in text
    assert TERM not in text


def test_a_code_of_a_later_export_refuses_a_note(scoring: ScorePlace) -> None:
    """The word has not the form of a code, so note could not know it for one."""
    late(scoring)
    note(scoring, "late-export", "The disk of sinventedapp2 was full.")
    row = WINDOW[-1] | {"submitter": "S-invented-app-2"}
    scoring.write_export((*ROWS, *WINDOW[:-1], row), exported_at=EXPORT_DUE + LATE_BY)
    with pytest.raises(IdentifierError, match="^the note on the late export: holds 1 code"):
        look(scoring)
    assert scoring.runs() == {}


def test_a_note_on_nothing_that_happened_refuses_nothing(scoring: ScorePlace) -> None:
    """The report does not show it, so its words do not matter."""
    note(scoring, "late-export", f"The {TERM} was closed.")
    scored = scoring.score()
    assert scored.missing_notes == ()
    assert TERM not in scoring.report(scored.commit)


def test_a_note_that_cannot_be_read_refuses_the_score(scoring: ScorePlace) -> None:
    note(scoring, "late-export", "Slow.")
    [path] = (scoring.records / "notes/cycle-01").glob("*.json")
    path.write_bytes(b"{")
    before = scoring.state()
    with pytest.raises(OpenEvalError, match="note 1 of cycle 1"):
        scoring.score(submitter_check=None)
    assert scoring.state() == before
