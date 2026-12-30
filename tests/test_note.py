# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval note: what it records, and what it refuses.

The repositories are throwaway ones with a local folder as the remote, as in lock_repo.py.
"""

import argparse
import re
import shutil
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier

import pytest

import open_evaluation
from conftest import git, match_id
from lock_repo import TERM, FakeClock, at
from open_evaluation import OpenEvalError, note
from open_evaluation.cli import build_parser, main
from open_evaluation.count import CountRun, GroupCounts, read_runs
from open_evaluation.lock_correction import read_lock
from open_evaluation.monitor_record import Checkpoint, MonitorRun
from open_evaluation.note import NoteError, add_note
from open_evaluation.notes import Note, alarm_finding, late_export_reason, monday_reason, read_notes
from open_evaluation.paths import PrivatePathError
from open_evaluation.publish import IdentifierError
from open_evaluation.records import ExistingRecordError, Records, RecordsError, read_export
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, term_hash
from open_evaluation.typed_json import encode
from relock_repo import correct, everything, release_template, wrong_template
from score_repo import LOCK_TAG, SECOND_LOCK, ScorePlace, copy_scoring
from test_fixed_monitoring import KEPT

__all__ = ["release_template", "wrong_template"]  # fixtures

TEXT = "The machine was off."
# A Thursday afternoon, outside every session.
THURSDAY = datetime(2027, 4, 22, 17, 5, 9, 250000, tzinfo=UTC)
# Cycle 1 was counted once, on the Monday of the second lock. Cycle 2 was counted twice.
FIRST_MISSED = date(2027, 3, 8)
EARLIER_COUNT, LAST_COUNT = date(2027, 3, 29), date(2027, 4, 19)
MISSED = (date(2027, 3, 22), date(2027, 4, 5), date(2027, 4, 12))
OFF = Checkpoint(100, -0.0625, -0.125, -0.03125, True)
QUIET = Checkpoint(200, -0.0625, -0.125, 0.03125, False)


def add_count(place: ScorePlace, day: date, missed: Sequence[date]) -> None:
    """A count of cycle 2, whose window is still open, that says that these Mondays had none."""
    export = read_export(place.data)
    run = CountRun(
        cycle=2,
        run_at=at(day, hour=8),
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        rows_after_run_date=0,
        eligible_in_window=22,
        eligible_by_group=GroupCounts(22, 0, 0, 0),
        missed_mondays=tuple(missed),
        stop=None,
    )
    place.store.keep_export(export)
    place.store.write_count(2, day, encode(run))


def count_path(place: ScorePlace) -> Path:
    return place.records / f"counts/cycle-01/{SECOND_LOCK}.json"


def add_monitoring(place: ScorePlace, *looks: Checkpoint) -> None:
    """The monitoring record of the first count, with these looks at 201 matches."""
    count = read_runs(place.store, 1)[0]
    size = {"count": 201}
    record: MonitorRun = replace(
        KEPT,
        count_date=count.run_date,
        data_version=count.data_version,
        matches_sha256=count.matches_sha256,
        scored_matches=201,
        reliability=(replace(KEPT.reliability[0], **size),),
        point_share=(replace(KEPT.point_share[1], **size),),
        checkpoints=looks,
    )
    place.store.write_monitoring(1, count.run_date, encode(record))


@pytest.fixture
def ready(scoring: ScorePlace) -> ScorePlace:
    """Two locked cycles with their missed Mondays, one of the first and three of the second."""
    [run] = read_runs(scoring.store, 1)
    count_path(scoring).write_bytes(encode(replace(run, missed_mondays=(FIRST_MISSED,))))
    add_count(scoring, EARLIER_COUNT, MISSED[:1])
    add_count(scoring, LAST_COUNT, MISSED)
    add_monitoring(scoring, OFF, QUIET)
    return scoring


def write(place: ScorePlace, cycle: int = 1, **options: object) -> int:
    place.assert_local()
    chosen = {"about": "late-export", "text": TEXT, "clock": FakeClock(THURSDAY)} | options
    return add_note(place.repo, place.records, cycle, **chosen)


def refused(
    place: ScorePlace,
    kind: type[OpenEvalError],
    match: str,
    cycle: int = 1,
    **options: object,
) -> None:
    """The note is refused, and nothing anywhere has changed."""
    before = everything(place)
    with pytest.raises(kind, match=match):
        write(place, cycle, **options)
    assert everything(place) == before


# What is recorded.


@pytest.mark.parametrize(
    ("cycle", "options", "dates", "checkpoint"),
    [
        (
            2,
            {"about": "missed-monday", "dates": (MISSED[2], MISSED[0])},
            (MISSED[0], MISSED[2]),
            None,
        ),
        (1, {"about": "late-export"}, (), None),
        (1, {"about": "missed-expiry"}, (), None),
        (1, {"about": "alarm", "checkpoint": 100}, (), 100),
    ],
    ids=["missed-monday", "late-export", "missed-expiry", "alarm"],
)
def test_a_note_adds_one_private_record_and_nothing_else(
    cycle: int,
    options: dict[str, object],
    dates: tuple[date, ...],
    checkpoint: int | None,
    ready: ScorePlace,
) -> None:
    before = everything(ready)
    assert write(ready, cycle, **options) == 1
    path = ready.records / f"notes/cycle-0{cycle}/note-1.json"
    expected = Note(
        cycle=cycle,
        noted_at=datetime(2027, 4, 22, 17, 5, 9, tzinfo=UTC),
        about=options["about"],
        dates=dates,
        checkpoint=checkpoint,
        text=TEXT,
    )
    assert path.read_bytes() == encode(expected)
    after = everything(ready)
    del after["all records"][path]
    assert after == before
    assert read_notes(ready.store, cycle) == (expected,)


@pytest.mark.parametrize("hours", [-14, 0, 9])
def test_the_time_is_kept_in_utc_at_any_hour_of_any_day(hours: int, ready: ScorePlace) -> None:
    zone = timezone(timedelta(hours=hours))
    write(ready, clock=lambda: THURSDAY.astimezone(zone))
    [found] = read_notes(ready.store, 1)
    assert found.noted_at.isoformat() == "2027-04-22T17:05:09+00:00"


def test_a_clock_without_a_zone_is_refused(ready: ScorePlace) -> None:
    refused(ready, NoteError, "time zone", clock=lambda: datetime(2027, 4, 22, 17))


def test_a_later_note_counts_and_the_earlier_one_keeps_its_bytes(ready: ScorePlace) -> None:
    write(ready, 2, about="missed-monday", dates=MISSED, text="First.")
    write(ready, 2, text="First export.")
    kept = {number: ready.store.note_file(2, number).read_bytes() for number in (1, 2)}
    assert write(ready, 2, about="missed-monday", dates=MISSED[:2], text="Later.") == 3
    assert write(ready, 2, text="Later export.") == 4
    notes = read_notes(ready.store, 2)
    assert [monday_reason(notes, day) for day in MISSED] == ["Later.", "Later.", "First."]
    assert late_export_reason(notes) == "Later export."
    assert {number: ready.store.note_file(2, number).read_bytes() for number in (1, 2)} == kept


def test_a_later_finding_counts(ready: ScorePlace) -> None:
    for text in ("First.", "Later."):
        write(ready, about="alarm", checkpoint=100, text=text)
    assert alarm_finding(read_notes(ready.store, 1), 100) == "Later."


def test_a_note_on_either_cycle_when_both_are_locked(ready: ScorePlace) -> None:
    """Cycle 2 is locked, and cycle 1 has no result yet. Each has its own missed Mondays."""
    of = {1: FIRST_MISSED, 2: MISSED[0]}
    for cycle, day in of.items():
        assert write(ready, cycle) == 1
        assert write(ready, cycle, about="missed-monday", dates=[day]) == 2
        assert [one.cycle for one in read_notes(ready.store, cycle)] == [cycle, cycle]
        other = of[3 - cycle]
        refused(ready, NoteError, str(other), cycle, about="missed-monday", dates=[other])


def test_a_checkout_of_main_with_a_new_file_does(ready: ScorePlace) -> None:
    """The checkout only leads to origin, so it can be at any commit and in any state."""
    ready.to_main()
    (ready.repo / "draft.txt").write_text("x")
    assert write(ready) == 1


@pytest.mark.parametrize("corrected", [False, True])
def test_a_note_on_a_corrected_lock(
    corrected: bool, wrong_template: ScorePlace, tmp_path: Path, no_flush: None
) -> None:
    place = copy_scoring(wrong_template, tmp_path)
    if corrected:
        correct(place)
    assert write(place) == 1
    refused(place, IdentifierError, "--text", text="MTEST 0000 0001 was late.")


# What is refused.


def test_a_cycle_without_a_finished_lock_is_refused(ready: ScorePlace) -> None:
    refused(ready, NoteError, "cycle 3 has no finished lock", 3)
    ready.store.write_pending(3, "a" * 40, b"lock", b"history")
    refused(ready, NoteError, "cycle 3 has no finished lock", 3)


def test_a_missed_monday_needs_a_date(ready: ScorePlace) -> None:
    refused(ready, NoteError, "needs --date", about="missed-monday")


@pytest.mark.parametrize(
    "day", [EARLIER_COUNT, date(2027, 3, 23), LAST_COUNT, date(2027, 4, 26)], ids=str
)
def test_a_date_that_the_last_count_does_not_list_is_refused(day: date, ready: ScorePlace) -> None:
    words = (
        f"{day} is not.*last count of cycle 2.*2027-03-22, 2027-04-05, 2027-04-12.*"
        "A Monday is listed from the next count on"
    )
    refused(ready, NoteError, words, 2, about="missed-monday", dates=(MISSED[0], day))


def test_a_missed_monday_can_have_its_note_after_the_next_count(scoring: ScorePlace) -> None:
    add_count(scoring, date(2027, 3, 22), ())
    of_day = {"about": "missed-monday", "dates": [EARLIER_COUNT]}
    refused(scoring, NoteError, "last count.*none.*next count", 2, **of_day)
    add_count(scoring, date(2027, 4, 5), [EARLIER_COUNT])
    assert write(scoring, 2, **of_day) == 1


def test_a_missed_monday_before_any_count_says_to_count_first(scoring: ScorePlace) -> None:
    words = "no count.*[Cc]ount first"
    refused(scoring, NoteError, words, 2, about="missed-monday", dates=MISSED)


def test_a_date_given_twice_is_refused(ready: ScorePlace) -> None:
    twice = (*MISSED, MISSED[0])
    refused(ready, NoteError, "2027-03-22.*twice", 2, about="missed-monday", dates=twice)


@pytest.mark.parametrize("about", ["late-export", "missed-expiry", "alarm"])
def test_a_date_for_another_subject_is_refused(about: str, ready: ScorePlace) -> None:
    checkpoint = 100 if about == "alarm" else None
    refused(ready, NoteError, "--date", about=about, dates=MISSED[:1], checkpoint=checkpoint)


@pytest.mark.parametrize("about", ["late-export", "missed-expiry", "missed-monday"])
def test_a_checkpoint_for_another_subject_is_refused(about: str, ready: ScorePlace) -> None:
    dates = [FIRST_MISSED] if about == "missed-monday" else ()
    refused(ready, NoteError, "--checkpoint", about=about, dates=dates, checkpoint=100)


def test_an_alarm_needs_a_checkpoint(ready: ScorePlace) -> None:
    refused(ready, NoteError, "needs --checkpoint", about="alarm")


def test_an_unknown_subject_is_refused(ready: ScorePlace) -> None:
    """The reader would refuse it for good."""
    refused(ready, OpenEvalError, "about", about="weather")


def test_a_checkpoint_whose_alarm_did_not_go_off_is_refused(ready: ScorePlace) -> None:
    refused(ready, NoteError, "checkpoint 200.*did not go off", about="alarm", checkpoint=200)


@pytest.mark.parametrize(("cycle", "checkpoint"), [(1, 300), (1, 150), (2, 100)])
def test_a_checkpoint_that_was_not_looked_at_is_refused(
    cycle: int, checkpoint: int, ready: ScorePlace
) -> None:
    words = f"no monitoring record.*cycle {cycle}.*checkpoint {checkpoint}.*open-eval monitor"
    refused(ready, NoteError, words, cycle, about="alarm", checkpoint=checkpoint)


def test_a_damaged_monitoring_record_is_refused(ready: ScorePlace) -> None:
    [path] = (ready.records / "monitoring/cycle-01").iterdir()
    path.write_bytes(path.read_bytes().replace(b'"alarm": false', b'"alarm": true'))
    refused(ready, RecordsError, "alarm of checkpoint 200", about="alarm", checkpoint=200)


@pytest.mark.parametrize("text", ["", " ", "a\nb", "a\tb", "caf\u00e9", "a\x00", "It\u2019s off."])
def test_a_text_that_is_not_one_line_of_ascii_is_refused(text: str, ready: ScorePlace) -> None:
    refused(ready, NoteError, "--text must be one line of printable ASCII", text=text)


def spaced(number: int) -> str:
    """The code of a match in a form that only a known code can be told by."""
    return f"MTEST 0000 {number:04d}"


# A club that both locks' exports have and no history has, in a form as that of spaced.
CLUB = "CTEST 0009"


# A match of the history, one of the export of the count, and the club.
@pytest.mark.parametrize("code", [spaced(1), spaced(101), CLUB])
def test_a_known_code_is_refused(code: str, ready: ScorePlace) -> None:
    refused(ready, IdentifierError, "--text: holds 1 code", text=f"{code} was late.")


def test_a_code_that_only_the_locks_export_has_is_refused(ready: ScorePlace) -> None:
    exports = {cycle: read_lock(ready.store, cycle).data_version for cycle in (1, 2)}
    assert exports[1] != exports[2]
    # The count read the export of the second lock, which has the club too.
    [run] = read_runs(ready.store, 1)
    assert run.data_version == exports[2]
    shutil.rmtree(ready.records / "exports" / exports[2])
    text = f"{CLUB} was late."
    refused(ready, IdentifierError, "--text: holds 1 code", text=text)
    shutil.rmtree(ready.records / "exports" / exports[1])
    assert write(ready, text=text) == 1


def test_text_in_the_form_of_a_code_is_refused(ready: ScorePlace) -> None:
    refused(ready, IdentifierError, "--text.*form of a code", text=f"{match_id(7777)} was late.")


def test_a_deleted_export_refuses_nothing(ready: ScorePlace) -> None:
    ready.delete_exports()
    refused(ready, IdentifierError, "holds 1 code", text=f"{spaced(1)} was late.")
    assert write(ready, text=f"{CLUB} was late.") == 1


def test_a_term_of_the_locks_list_or_of_mains_is_refused(ready: ScorePlace) -> None:
    ready.merge({str(HASH_LIST): f"{term_hash('purple giraffe')}\n"}, pull=False)
    # The first is only in the list of the lock, and the second only in that of main.
    for term in (TERM, "purple giraffe"):
        refused(ready, ForbiddenTermError, "--text", text=f"A {term} was in the way.")


def test_an_origin_without_the_lock_is_refused(ready: ScorePlace) -> None:
    git(ready.origin, "update-ref", "-d", LOCK_TAG)
    refused(ready, ScoreError, "origin has no cycle-01-lock")


def test_records_inside_a_checkout_are_refused(ready: ScorePlace) -> None:
    with pytest.raises(PrivatePathError):
        add_note(ready.repo, ready.repo / "records", 1, about="late-export", text=TEXT)
    assert not (ready.repo / "records").exists()


# With what is there.


@pytest.mark.parametrize("kind", ["odd", "gap", "broken link", "link"])
def test_nothing_is_added_to_notes_that_cannot_be_read(
    kind: str, ready: ScorePlace, tmp_path: Path
) -> None:
    write(ready)
    second = ready.store.note_file(1, 2)
    if kind == "odd":
        second.write_bytes(b"{}")
    elif kind == "gap":
        ready.store.note_file(1, 1).rename(second)
    else:
        second.symlink_to(tmp_path / "elsewhere")
        if kind == "link":
            (tmp_path / "elsewhere").write_bytes(b"{}")
    listed = sorted(second.parent.iterdir())
    before = everything(ready)
    with pytest.raises((OpenEvalError, OSError)):
        write(ready, text="Later.")
    assert everything(ready) == before
    assert sorted(second.parent.iterdir()) == listed
    if kind == "link":
        assert (tmp_path / "elsewhere").read_bytes() == b"{}"
    assert second.is_symlink() == kind.endswith("link")


def test_a_note_that_arrives_before_the_write_is_kept(ready: ScorePlace) -> None:
    clock = FakeClock(THURSDAY, on_call=1, action=lambda: write(ready, text="The other."))
    assert write(ready, clock=clock) == 2
    assert [one.text for one in read_notes(ready.store, 1)] == ["The other.", TEXT]


def test_notes_at_the_same_time_replace_nothing(ready: ScorePlace) -> None:
    write(ready, text="Before.")
    before = ready.store.note_file(1, 1).read_bytes()
    together = Barrier(4)

    def now() -> datetime:
        """The last step before the write, so all four write at once."""
        together.wait(timeout=60)
        return THURSDAY

    def one(name: int) -> tuple[str, int | None]:
        text = f"Writer {name}."
        try:
            return text, write(ready, text=text, clock=now)
        except ExistingRecordError as error:
            assert "Run note again" in str(error)
            return text, None

    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(one, range(4)))
    won = {number: text for text, number in found if number is not None}
    assert won
    notes = read_notes(ready.store, 1)
    assert dict(enumerate((one.text for one in notes), start=1)) == {1: "Before."} | won
    assert ready.store.note_file(1, 1).read_bytes() == before


# The command.


def run(place: ScorePlace, *more: str, cycle: int = 1) -> int:
    place.assert_local()
    folders = ["--records", str(place.records), "--repo", str(place.repo)]
    return main(["note", *folders, "--cycle", str(cycle), *more])


def test_the_options_are_exactly_these() -> None:
    parser = build_parser()
    [commands] = [one for one in parser._actions if isinstance(one, argparse._SubParsersAction)]
    found = {name for one in commands.choices["note"]._actions for name in one.option_strings}
    wanted = {"--records", "--repo", "--cycle", "--about", "--date", "--checkpoint", "--text"}
    assert found == wanted | {"-h", "--help"}


@pytest.mark.parametrize(
    ("more", "dates", "checkpoint"),
    [
        (["--about", "missed-expiry"], (), None),
        (["--about", "alarm", "--checkpoint", "300"], (), 300),
        (
            ["--about", "missed-monday", "--date", "2027-03-15", "--date", "2027-03-08"],
            (date(2027, 3, 15), date(2027, 3, 8)),
            None,
        ),
    ],
)
def test_the_command_passes_only_what_its_options_hold(
    more: list[str],
    dates: tuple[date, ...],
    checkpoint: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def stand_in(*args: object, **options: object) -> int:
        given.append((args, options))
        return 1

    monkeypatch.setattr(note, "add_note", stand_in)
    assert (
        main(["note", "--records", "/a", "--repo", "b", "--cycle", "3", *more, "--text", "c"]) == 0
    )
    wanted = {"about": more[1], "dates": dates, "checkpoint": checkpoint, "text": "c"}
    [(args, options)] = given
    assert args == (Path("b"), Path("/a"), 3)
    assert options | {"dates": tuple(options["dates"])} == wanted


def test_the_default_clock_is_the_real_one(ready: ScorePlace) -> None:
    before = datetime.now(UTC).replace(microsecond=0)
    assert run(ready, "--about", "late-export", "--text", TEXT) == 0
    [found] = read_notes(ready.store, 1)
    assert before <= found.noted_at <= datetime.now(UTC)


def test_no_environment_variable_is_read() -> None:
    folder = Path(open_evaluation.__file__).parent
    for name in ("note.py", "notes.py"):
        assert not re.search(r"\bos\b|environ|getenv", (folder / name).read_text())


@pytest.mark.parametrize(
    ("cycle", "more", "subject"),
    [
        (
            2,
            ["--about", "missed-monday", "--date", "2027-04-05", "--date", "2027-03-22"],
            "the reason of the missed Mondays 2027-03-22, 2027-04-05",
        ),
        (1, ["--about", "late-export"], "the reason of the late export"),
        (1, ["--about", "missed-expiry"], "the reason of the missed expiry runs"),
        (
            1,
            ["--about", "alarm", "--checkpoint", "100"],
            "the finding on the alarm of checkpoint 100",
        ),
    ],
)
def test_the_output_says_what_was_recorded_and_where(
    cycle: int,
    more: list[str],
    subject: str,
    ready: ScorePlace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(ready, *more, "--text", TEXT, cycle=cycle) == 0
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        f"cycle {cycle}, note 1: {subject} is recorded",
        f"record: {Records(ready.records).root}/notes/cycle-0{cycle}/note-1.json",
        "A report of the cycle that is made after this can show this text to the public. A later "
        "note on the same thing counts instead of this one.",
    ]
    assert err == ""


def test_a_refusal_of_the_command_shows_no_known_code(
    ready: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(ready, "--about", "late-export", "--text", f"{spaced(1)} was late.") == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.startswith("open-eval: --text: ")
    assert "MTEST" not in err


@pytest.mark.parametrize(
    "more",
    [
        ["--about", "weather", "--text", TEXT],
        ["--about", "late-export"],
        ["--text", TEXT],
        ["--about", "alarm", "--checkpoint", "150", "--text", TEXT],
        ["--about", "missed-monday", "--date", "20270308", "--text", TEXT],
        ["--about", "missed-monday", "--date", "2027-02-30", "--text", TEXT],
    ],
)
def test_an_option_that_cannot_be_is_refused(more: list[str], ready: ScorePlace) -> None:
    before = everything(ready)
    with pytest.raises(SystemExit) as stop:
        run(ready, *more)
    assert stop.value.code == 2
    assert everything(ready) == before
