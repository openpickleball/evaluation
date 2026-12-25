# SPDX-License-Identifier: AGPL-3.0-or-later
"""No state may stop delete-exports for good, or keep a file past 18 months without a word."""

import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import at
from monitor_data import CALM, EVEN_HISTORY, MONDAYS, Folder, spread, window_rows
from open_evaluation.cli import main
from open_evaluation.count import CountRun, read_runs
from open_evaluation.records import Deletion, Export, Records, RecordsError
from open_evaluation.retention import month_limit
from relock_repo import correct, release_template, wrong_template
from retention_repo import (
    AT_FIRST_LOCK,
    AT_SECOND_LOCK,
    LATER,
    NEWEST,
    SCORING,
    WEEKLY,
    Kept,
    build,
    run_command,
)
from score_repo import ScorePlace
from test_monitor import START, folder
from test_note import ready, write
from test_reason_rules import wrong
from test_retention import kept, kept_template
from test_retention_doubts import main_with

__all__ = [  # fixtures
    "folder",
    "kept",
    "kept_template",
    "ready",
    "release_template",
    "wrong",
    "wrong_template",
]

EXPORTS = {
    one.data_version: one for one in (AT_FIRST_LOCK, WEEKLY, AT_SECOND_LOCK, NEWEST, SCORING)
}
# Every export of the helper is past 18 months.
FAR = date(2028, 11, 6)
WEEK = timedelta(days=7)


def files_left(place: Kept) -> list[str]:
    """What can still hold a code."""
    names = ("matches.csv", "history.csv", "submitters.csv", "predictions-locked.csv")
    root = place.store.root
    return [path.relative_to(root).as_posix() for path in root.rglob("*") if path.name in names]


def by_hand(place: Kept, *versions: str, leave_folder: bool) -> None:
    for version in versions:
        there = place.store.export_folder(version)
        for path in there.iterdir():
            path.unlink()
        if not leave_folder:
            there.rmdir()


def goes_on(place: Kept, day: date) -> None:
    """Both commands still work on an empty folder of exports."""
    assert (place.store.root / "exports").is_dir()
    assert place.store.exports() == {}
    assert run_command(place, day, "--delete") == 0
    assert main(["exports", "--records", str(place.store.root)]) == 0


# The last folder of an export goes with a deletion.


def test_the_last_folder_that_was_left_goes_with_what_was_made_from_it(kept: Kept) -> None:
    others = set(EXPORTS) - {AT_FIRST_LOCK.data_version}
    by_hand(kept, *others, leave_folder=False)
    by_hand(kept, AT_FIRST_LOCK.data_version, leave_folder=True)
    assert run_command(kept, LATER, "--delete") == 0
    goes_on(kept, LATER + timedelta(days=1))


def test_the_deletions_of_a_run_do_not_stop_it(kept: Kept) -> None:
    by_hand(kept, SCORING.data_version, leave_folder=False)
    assert run_command(kept, FAR, "--delete") == 0
    assert files_left(kept) == []
    goes_on(kept, FAR + WEEK)


def test_a_folder_that_was_left_as_the_guide_says_does_not_stop_the_next_run(kept: Kept) -> None:
    by_hand(kept, SCORING.data_version, leave_folder=True)
    assert run_command(kept, FAR, "--delete") == 0
    assert files_left(kept) == []
    # The last folder of all went by hand later.
    if kept.store.exports():
        kept.store.export_folder(SCORING.data_version).rmdir()
    goes_on(kept, FAR + WEEK)


def empty_after_a_deletion(store: Records) -> None:
    """Take every export out by hand, and then have a rule delete one that no record names."""
    for version in store.exports():
        shutil.rmtree(store.export_folder(version))
    other = Export(b"another export")
    store.keep_export(other)
    version = other.data_version
    file = f"exports/{version}/matches.csv"
    day = date(2027, 3, 1)
    store.delete_export(
        Deletion(version, other.matches_sha256, day, at(day), "next-count", (file,))
    )
    assert (store.root / "exports").is_dir() and store.exports() == {}


@pytest.fixture
def counted(folder: Folder) -> CountRun:
    folder.lock()
    rows = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 30), CALM)]
    return folder.count(MONDAYS[0], rows)


def test_monitor_goes_on_after_a_recorded_deletion_of_another_export(
    folder: Folder, counted: CountRun
) -> None:
    empty_after_a_deletion(folder.store)
    [step] = folder.monitor()
    assert not step.run.export_kept


def test_a_note_can_be_written_after_a_recorded_deletion_of_another_export(
    ready: ScorePlace,
) -> None:
    empty_after_a_deletion(ready.store)
    assert write(ready) == 1


def test_a_correction_can_be_made_after_a_recorded_deletion_of_another_export(
    wrong: ScorePlace,
) -> None:
    empty_after_a_deletion(wrong.store)
    assert correct(wrong).correction.number == 1


def test_a_missing_folder_of_exports_is_refused_whatever_was_deleted(ready: ScorePlace) -> None:
    empty_after_a_deletion(ready.store)
    (ready.records / "exports").rmdir()
    with pytest.raises(RecordsError, match="Is its disk there"):
        write(ready)
    with pytest.raises(RecordsError, match="Is its disk there"):
        [first, *_] = read_runs(ready.store, 1)
        ready.store.kept_matches(first.data_version, first.matches_sha256)
    assert main(["exports", "--records", str(ready.records)]) == 2


def test_delete_exports_refuses_a_missing_folder_whatever_was_deleted(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    empty_after_a_deletion(kept.store)
    (kept.store.root / "exports").rmdir()
    assert run_command(kept, FAR, "--delete") == 2
    error = capsys.readouterr().err
    assert "Is its disk there" in error and "make" in error and "empty folder" in error


# A correction that cannot be used.


def unusable_correction(place: Kept) -> None:
    """A tag of a correction whose record is not one. relock cannot repair it."""
    tag = "cycle-01-lock-r1"
    commit = git(
        place.repo, "commit-tree", "cycle-01-lock^{tree}", "-p", "cycle-01-lock", "-m", "Correct"
    ).strip()
    git(place.repo, "tag", tag, commit)
    git(place.repo, "push", "-q", "origin", tag)
    record = place.store.root / "corrections/cycle-01/r1.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}")


def test_an_unusable_correction_does_not_stop_a_deletion(kept: Kept) -> None:
    unusable_correction(kept)
    assert run_command(kept, LATER, "--delete") == 0
    assert WEEKLY.data_version not in kept.store.exports()


def test_a_rehearsal_with_an_unusable_correction_is_still_refused(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    (kept.folder / "rehearsal").mkdir()
    rehearsal = build(kept.folder / "rehearsal", "Rehearse")
    unusable_correction(rehearsal)
    before = kept.state_of_records()
    assert main_with(kept.store, rehearsal.repo) == 2
    assert kept.state_of_records() == before
    assert "does not match cycles/01/lock.md" in capsys.readouterr().err


# The copies that the command cannot reach.


def test_a_run_that_stops_names_the_copies_of_what_did_go(
    kept: Kept, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, *_ = [one.data_version for one in kept.read(LATER).due]
    real = Records.delete_export

    def delete(store: Records, deletion: Deletion) -> None:
        real(store, deletion)
        kept.run(2, EXPORTS[second], LATER)

    monkeypatch.setattr(Records, "delete_export", delete)
    assert run_command(kept, LATER, "--delete") == 2
    assert first not in kept.store.exports() and second in kept.store.exports()
    [told] = [line for line in capsys.readouterr().out.splitlines() if "encrypted backup" in line]
    assert first in told and second not in told


def test_a_run_that_deletes_nothing_names_no_copies(
    kept: Kept, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(store: Records, deletion: Deletion) -> None:
        raise RecordsError("no")

    monkeypatch.setattr(Records, "delete_export", refuse)
    assert run_command(kept, LATER, "--delete") == 2
    assert "encrypted backup" not in capsys.readouterr().out


# The 18 months of an export start with exported_at.


def test_a_scoring_export_that_is_read_again_after_its_deletion_is_still_old(kept: Kept) -> None:
    limit = month_limit(date(2027, 4, 12))
    assert limit == date(2028, 10, 12)
    assert run_command(kept, limit, "--delete") == 0
    assert SCORING.data_version not in kept.store.exports()
    again = limit + timedelta(days=1)
    kept.run(1, SCORING, again)
    [found] = [one for one in kept.read(again).due if one.data_version == SCORING.data_version]
    assert (found.first_day, found.rule) == (date(2027, 4, 12), "eighteen-months")


# Files that nothing would ever name.


def test_a_strange_name_among_the_exports_is_named(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    strange = kept.store.root / "exports/743b0aa2114e.old"
    strange.mkdir()
    (strange / "matches.csv").write_bytes(b"matches")
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert str(strange) in error and "by hand" in error
    assert (strange / "matches.csv").is_file()
    assert WEEKLY.data_version not in kept.store.exports()


def test_the_files_of_a_run_without_a_record_are_named(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    run = kept.store.root / "scores/cycle-01/run-9"
    run.mkdir()
    (run / "submitters.csv").write_bytes(b"codes")
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert str(run) in error and "by hand" in error
    assert (run / "submitters.csv").is_file()
    assert WEEKLY.data_version not in kept.store.exports()


# Each refusal names its way out.


def damaged_matches(place: Kept) -> None:
    (place.store.export_folder(WEEKLY.data_version) / "matches.csv").write_bytes(b"other")


def folder_among_the_files(place: Kept) -> None:
    (place.store.export_folder(WEEKLY.data_version) / "more").mkdir()


def damaged_count(place: Kept) -> None:
    next((place.store.root / "counts/cycle-01").iterdir()).write_text("{}")


def damaged_lock(place: Kept) -> None:
    (place.store.root / "locks/cycle-01/lock.json").write_text("{}")


def no_runs(place: Kept) -> None:
    shutil.rmtree(place.store.root / "scores")


def no_locks(place: Kept) -> None:
    shutil.rmtree(place.store.root / "locks/cycle-02")


def no_origin(place: Kept) -> None:
    place.origin.rename(place.folder / "away.git")


def a_later_record(place: Kept) -> None:
    place.count(2, NEWEST, LATER + WEEK)


def no_local_tag(place: Kept) -> None:
    git(place.repo, "tag", "-d", "cycle-01-lock")


BACKUP = "from the encrypted backup"


@pytest.mark.parametrize(
    ("spoil", "words"),
    [
        (damaged_matches, (WEEKLY.data_version, BACKUP, "leave its folder")),
        (folder_among_the_files, ("more", "by hand")),
        (damaged_count, ("counts/cycle-01", BACKUP)),
        (damaged_lock, ("lock", BACKUP)),
        (no_runs, ("score run", BACKUP, "another machine")),
        (no_locks, ("lock of cycle 2", BACKUP)),
        (no_origin, ("origin can be reached",)),
        (a_later_record, ("clock", "wait until")),
        (no_local_tag, ("git fetch --tags",)),
    ],
)
def test_a_refusal_says_what_to_do(
    spoil, words: tuple[str, ...], kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    spoil(kept)
    before = kept.state_of_records()
    assert run_command(kept, LATER, "--delete") == 2
    assert kept.state_of_records() == before
    error = capsys.readouterr().err
    for word in words:
        assert word in error


def test_a_keep_that_is_not_there_says_what_to_do(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_command(kept, LATER, "--keep", "0123456789ab") == 2
    assert "without that --keep" in capsys.readouterr().err


def test_a_damaged_export_can_be_taken_out_as_the_message_says(kept: Kept) -> None:
    damaged_matches(kept)
    path: Path = kept.store.export_folder(WEEKLY.data_version) / "matches.csv"
    path.unlink()
    assert run_command(kept, LATER, "--delete") == 0
