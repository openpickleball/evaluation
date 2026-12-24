# SPDX-License-Identifier: AGPL-3.0-or-later
"""The notes in the records folder: how they are numbered and kept, read, and looked up."""

import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from threading import Barrier

import pytest

from open_evaluation.monitor_record import read_monitoring
from open_evaluation.notes import (
    Note,
    alarm_finding,
    late_export_reason,
    missed_expiry_reason,
    monday_reason,
    read_notes,
)
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import ExistingRecordError, Records, RecordsError
from open_evaluation.typed_json import JsonError, encode

FIRST, SECOND, THIRD = date(2027, 3, 8), date(2027, 3, 15), date(2027, 3, 22)
NOTE = Note(
    cycle=1,
    noted_at=datetime(2027, 3, 18, 17, 5, 9, tzinfo=UTC),
    about="missed-monday",
    dates=(FIRST, SECOND),
    checkpoint=None,
    text="The machine was off.",
)
ALARM = replace(NOTE, about="alarm", dates=(), checkpoint=100, text="Short games.")
EXPORT = replace(NOTE, about="late-export", dates=(), text="The network was down.")
EXPIRY = replace(NOTE, about="missed-expiry", dates=(), text="The job was paused.")


@pytest.fixture
def store(tmp_path: Path) -> Records:
    return Records(tmp_path / "records")


def files_in(store: Records) -> dict[str, bytes]:
    return {
        path.relative_to(store.root).as_posix(): path.read_bytes()
        for path in store.root.rglob("*")
        if path.is_file()
    }


# The files.


def test_notes_are_numbered_from_1_for_each_cycle(store: Records) -> None:
    assert store.notes(1) == {}
    assert [store.add_note(1, b"a"), store.add_note(1, b"b"), store.add_note(12, b"c")] == [1, 2, 1]
    assert files_in(store) == {
        "notes/cycle-01/note-1.json": b"a",
        "notes/cycle-01/note-2.json": b"b",
        "notes/cycle-12/note-1.json": b"c",
    }
    assert store.notes(1) == {1: b"a", 2: b"b"}
    assert store.note_file(12, 1) == store.root / "notes/cycle-12/note-1.json"


def test_notes_come_in_the_order_of_their_numbers(store: Records) -> None:
    for number in range(1, 12):
        assert store.add_note(1, str(number).encode()) == number
    assert list(store.notes(1).items()) == [
        (number, str(number).encode()) for number in range(1, 12)
    ]


def test_a_number_that_was_used_is_not_filled_again(store: Records) -> None:
    """A deleted note that is not the last one stays visible as a gap, which the reader refuses."""
    for text in (b"a", b"b", b"c"):
        store.add_note(1, text)
    (store.root / "notes/cycle-01/note-2.json").unlink()
    assert store.add_note(1, b"d") == 4
    assert store.notes(1) == {1: b"a", 3: b"c", 4: b"d"}


def test_a_file_with_another_name_is_no_note(store: Records) -> None:
    store.add_note(1, b"a")
    for name in (
        ".new-abc",
        "note-02.json",
        "note-0.json",
        "note-2.json~",
        "note-x.json",
        "2.json",
    ):
        (store.root / "notes/cycle-01" / name).write_bytes(b"x")
    assert store.notes(1) == {1: b"a"}
    assert store.add_note(1, b"b") == 2


def test_notes_are_private_to_their_owner(store: Records) -> None:
    before = os.umask(0)
    try:
        store.add_note(1, b"a")
    finally:
        os.umask(before)
    for path in (store.root, *store.root.rglob("*")):
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600), path


def test_the_disk_holds_the_name_of_every_new_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flushed: set[Path] = set()
    monkeypatch.setattr(
        "os.fsync", lambda handle: flushed.add(Path(os.readlink(f"/proc/self/fd/{handle}")))
    )
    root = (tmp_path / "records").resolve()
    Records(root).add_note(1, b"a")
    assert {root, root / "notes", root / "notes/cycle-01"} <= flushed


@pytest.mark.parametrize("name", ["notes", "notes/cycle-01"])
def test_no_note_goes_through_a_link_into_a_checkout(name: str, store: Records, repo: Path) -> None:
    link = store.root / name
    link.parent.mkdir(parents=True)
    (repo / "inside").mkdir()
    link.symlink_to(repo / "inside")
    with pytest.raises(PrivatePathError):
        store.add_note(1, b"a")
    with pytest.raises(PrivatePathError):
        store.notes(1)
    assert list((repo / "inside").iterdir()) == []


def test_a_note_that_is_a_link_into_a_checkout_is_not_read(store: Records, repo: Path) -> None:
    store.add_note(1, b"a")
    (repo / "note.json").write_bytes(b"public")
    (store.root / "notes/cycle-01/note-2.json").symlink_to(repo / "note.json")
    with pytest.raises(PrivatePathError):
        store.notes(1)


@pytest.mark.parametrize("target", ["there", "gone"])
def test_a_note_is_never_written_through_an_earlier_link(
    target: str, store: Records, tmp_path: Path
) -> None:
    store.add_note(1, b"a")
    if target == "there":
        (tmp_path / target).write_bytes(b"b")
    link = store.root / "notes/cycle-01/note-2.json"
    link.symlink_to(tmp_path / target)
    # The name is taken, whatever is behind it.
    assert store.add_note(1, b"c") == 3
    assert link.is_symlink()
    assert (tmp_path / target).exists() == (target == "there")
    if target == "there":
        assert (tmp_path / target).read_bytes() == b"b"


# A folder that is there by name only, as when its disk is away.


def broken(path: Path, kind: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "a plain file":
        path.write_bytes(b"x")
    else:
        path.symlink_to(path.parent / "away")


@pytest.mark.parametrize("kind", ["a broken link", "a plain file"])
@pytest.mark.parametrize("name", ["notes", "notes/cycle-01"])
def test_a_notes_folder_that_cannot_be_read_is_not_taken_for_no_notes(
    name: str, kind: str, store: Records
) -> None:
    broken(store.root / name, kind)
    words = f"{re.escape(str(store.root / name))} cannot be read as a folder"
    for use in (
        lambda: store.notes(1),
        lambda: read_notes(store, 1),
        lambda: store.add_note(1, b"a"),
    ):
        with pytest.raises(RecordsError, match=words) as refusal:
            use()
        assert not isinstance(refusal.value, ExistingRecordError)
    # Another cycle has its own folder.
    if name != "notes":
        assert store.notes(2) == {}


@pytest.mark.parametrize("kind", ["a broken link", "a plain file"])
@pytest.mark.parametrize("name", ["monitoring", "monitoring/cycle-01"])
def test_a_monitoring_folder_that_cannot_be_read_is_not_taken_for_no_records(
    name: str, kind: str, store: Records
) -> None:
    broken(store.root / name, kind)
    words = f"{re.escape(str(store.root / name))} cannot be read as a folder"
    for use in (
        lambda: store.monitoring(1),
        lambda: read_monitoring(store, 1),
        lambda: store.write_monitoring(1, FIRST, b"a"),
    ):
        with pytest.raises(RecordsError, match=words) as refusal:
            use()
        assert not isinstance(refusal.value, ExistingRecordError)


def test_a_link_to_a_folder_that_is_there_does(store: Records, tmp_path: Path) -> None:
    for name in ("notes", "monitoring"):
        (tmp_path / name).mkdir()
        store.root.mkdir(exist_ok=True)
        (store.root / name).symlink_to(tmp_path / name)
    assert (store.notes(1), store.monitoring(1)) == ({}, {})
    assert store.add_note(1, b"a") == 1
    store.write_monitoring(1, FIRST, b"b")
    assert (store.notes(1), store.monitoring(1)) == ({1: b"a"}, {FIRST: b"b"})


# Two at the same time.


def test_the_loser_of_a_number_is_told_to_run_note_again(
    store: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other one writes while this one has its note on the disk under no name yet."""
    waiting = [b"the other"]

    def rival(handle: int) -> None:
        if waiting:
            assert store.add_note(1, waiting.pop()) == 1

    monkeypatch.setattr("os.fsync", rival)
    with pytest.raises(ExistingRecordError, match="cycle 1 just now.*Run note again"):
        store.add_note(1, b"mine")
    assert files_in(store) == {"notes/cycle-01/note-1.json": b"the other"}


def test_threads_never_share_a_number(store: Records) -> None:
    store.add_note(1, b"first")
    together = Barrier(8)

    def add(name: int) -> tuple[bytes, int | None]:
        together.wait()
        try:
            return str(name).encode(), store.add_note(1, str(name).encode())
        except ExistingRecordError:
            return str(name).encode(), None

    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(add, range(8)))
    won = {number: text for text, number in found if number is not None}
    assert won
    assert store.notes(1) == {1: b"first"} | won
    assert sorted(store.notes(1)) == list(range(1, len(won) + 2))


ADD_MANY = """
import sys
from pathlib import Path
from open_evaluation.records import ExistingRecordError, Records
store = Records(Path(sys.argv[1]))
for one in range(15):
    while True:
        try:
            print(store.add_note(1, f"{sys.argv[2]}-{one}".encode()), f"{sys.argv[2]}-{one}")
            break
        except ExistingRecordError:
            pass
"""


def test_processes_never_share_or_replace_a_number(store: Records) -> None:
    started = [
        subprocess.Popen(
            [sys.executable, "-c", ADD_MANY, str(store.root), name],
            stdout=subprocess.PIPE,
            text=True,
        )
        for name in ("a", "b", "c")
    ]
    told = [line.split() for one in started for line in one.communicate()[0].splitlines()]
    assert [one.returncode for one in started] == [0, 0, 0]
    assert len(told) == 45
    assert store.notes(1) == {
        number: text.encode() for number, text in sorted((int(n), t) for n, t in told)
    }
    assert list(store.notes(1)) == list(range(1, 46))


# The reader.


def keep(store: Records, *notes: Note) -> None:
    for note in notes:
        store.add_note(1, encode(note))


def test_the_notes_are_read_in_order(store: Records) -> None:
    assert read_notes(store, 1) == ()
    keep(store, NOTE, ALARM, EXPORT, EXPIRY)
    assert read_notes(store, 1) == (NOTE, ALARM, EXPORT, EXPIRY)
    assert read_notes(store, 2) == ()


def test_the_reader_does_not_ask_whether_the_alarm_exists(store: Records) -> None:
    keep(store, *(replace(ALARM, checkpoint=one) for one in (100, 200, 300)))
    assert len(read_notes(store, 1)) == 3


@pytest.mark.parametrize("gone", [1, 2])
def test_a_gap_is_refused(gone: int, store: Records) -> None:
    keep(store, NOTE, ALARM, EXPORT)
    (store.root / f"notes/cycle-01/note-{gone}.json").unlink()
    with pytest.raises(RecordsError, match="gap"):
        read_notes(store, 1)


type Json = dict[str, object]


def setting(base: Note, **values: object) -> Callable[[], Json]:
    return lambda: json.loads(encode(base)) | values


def without(name: str) -> Callable[[], Json]:
    return lambda: {key: value for key, value in setting(NOTE)().items() if key != name}


ODD: dict[str, Callable[[], Json]] = {
    "another cycle": setting(NOTE, cycle=2),
    "an extra field": setting(NOTE, more=1),
    "no checkpoint field": without("checkpoint"),
    "no text field": without("text"),
    "an unknown subject": setting(EXPORT, about="weather"),
    "no time zone": setting(NOTE, noted_at="2027-03-18T17:05:09"),
    "a time that is not UTC": setting(NOTE, noted_at="2027-03-18T17:05:09+01:00"),
    "a missed Monday without a date": setting(NOTE, dates=[]),
    "a date twice": setting(NOTE, dates=["2027-03-08", "2027-03-15", "2027-03-08"]),
    "a date that is no Monday": setting(NOTE, dates=["2027-03-09"]),
    "a date that does not exist": setting(NOTE, dates=["2027-02-30"]),
    "dates of a late export": setting(EXPORT, dates=["2027-03-08"]),
    "dates of a missed expiry run": setting(EXPIRY, dates=["2027-03-08"]),
    "dates of an alarm": setting(ALARM, dates=["2027-03-08"]),
    "an alarm without a checkpoint": setting(ALARM, checkpoint=None),
    "a checkpoint that is none": setting(ALARM, checkpoint=150),
    "a checkpoint that is text": setting(ALARM, checkpoint="100"),
    "the checkpoint of a missed Monday": setting(NOTE, checkpoint=100),
    "the checkpoint of a late export": setting(EXPORT, checkpoint=100),
    "the checkpoint of a missed expiry run": setting(EXPIRY, checkpoint=100),
    "no text": setting(NOTE, text=""),
    "a blank text": setting(NOTE, text="  "),
    "a text of two lines": setting(NOTE, text="a\nb"),
    "a text that is not ASCII": setting(NOTE, text="caf\u00e9"),
}


@pytest.mark.parametrize("name", ODD)
def test_an_odd_note_is_refused_and_named(name: str, store: Records) -> None:
    keep(store, NOTE)
    store.add_note(1, json.dumps(ODD[name]()).encode())
    with pytest.raises(RecordsError, match="note 2 of cycle 1") as refusal:
        read_notes(store, 1)
    assert not isinstance(refusal.value, JsonError)


@pytest.mark.parametrize("base", [NOTE, ALARM, EXPORT, EXPIRY], ids=lambda note: note.about)
def test_the_same_edit_that_changes_nothing_is_read(base: Note, store: Records) -> None:
    """So each refusal above is for what its case changes."""
    store.add_note(1, json.dumps(setting(base)()).encode())
    assert read_notes(store, 1) == (base,)


# The note in force.


def test_without_a_note_there_is_no_reason() -> None:
    assert monday_reason((), FIRST) is None
    assert late_export_reason(()) is None
    assert missed_expiry_reason(()) is None
    assert alarm_finding((), 100) is None


def test_a_later_note_for_some_dates_leaves_the_others() -> None:
    notes = (
        replace(NOTE, dates=(FIRST, SECOND, THIRD), text="First."),
        replace(NOTE, dates=(THIRD, FIRST), text="Later."),
    )
    assert [monday_reason(notes, day) for day in (FIRST, SECOND, THIRD)] == [
        "Later.",
        "First.",
        "Later.",
    ]
    assert monday_reason(notes, date(2027, 3, 29)) is None


@pytest.mark.parametrize(
    ("base", "look"),
    [
        (EXPORT, late_export_reason),
        (EXPIRY, missed_expiry_reason),
        (ALARM, lambda notes: alarm_finding(notes, 100)),
    ],
    ids=["late-export", "missed-expiry", "alarm"],
)
def test_the_last_note_on_a_thing_counts_and_no_other_thing_has_it(
    base: Note, look: Callable[[tuple[Note, ...]], str | None]
) -> None:
    others = tuple(
        replace(one, text="Other.")
        for one in (NOTE, EXPORT, EXPIRY, ALARM)
        if one.about != base.about
    )
    assert look(others) is None
    notes = (replace(base, text="First."), replace(base, text="Later."), *others)
    assert look(notes) == "Later."


def test_each_checkpoint_has_its_own_finding() -> None:
    notes = (ALARM, replace(ALARM, checkpoint=200, text="Rally scoring."))
    assert [alarm_finding(notes, one) for one in (100, 200, 300)] == [
        "Short games.",
        "Rally scoring.",
        None,
    ]


def test_the_report_can_import_the_notes_without_a_cycle() -> None:
    """cycle_result will read the notes, so they must not lead back to it."""
    code = (
        "import sys, open_evaluation.notes\n"
        "print([n for n in ('cycle_result', 'run_record', 'score_export', 'deviations')"
        " if f'open_evaluation.{n}' in sys.modules])"
    )
    found = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert found.stdout == "[]\n"
