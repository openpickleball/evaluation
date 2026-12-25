# SPDX-License-Identifier: AGPL-3.0-or-later
"""Doubts that keep an export: another repository, a record in between, days of another reading."""

import json
import os
import shutil
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import git
from export_rows import counts_json, export_csv, export_row
from lock_repo import at
from open_evaluation import OpenEvalError, retention
from open_evaluation.records import Deletion, Export, Records
from open_evaluation.retention import month_limit, read_retention
from retention_repo import (
    AT_SECOND_LOCK,
    LATER,
    REPORTED,
    SCORING,
    WEEKLY,
    Kept,
    build,
    run_command,
)
from score_repo import ScorePlace
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures


def refused(place: Kept, match: str, today: date = LATER) -> None:
    before = place.state_of_records()
    with pytest.raises(OpenEvalError, match=match):
        place.read(today)
    assert run_command(place, today, "--delete") == 2
    assert place.state_of_records() == before


# Another repository.


def test_a_rehearsal_with_the_same_cycle_numbers_deletes_nothing(kept: Kept) -> None:
    """The real cycle 1 has no report yet, and the rehearsal has an old one."""
    kept.publish({"cycles/01/report.md": None}, REPORTED)
    (kept.folder / "rehearsal").mkdir()
    rehearsal = build(kept.folder / "rehearsal", "Rehearse")
    assert rehearsal.store.locked_cycles() == kept.store.locked_cycles()
    before = kept.state_of_records()
    code = main_with(kept.store, rehearsal.repo)
    assert kept.state_of_records() == before
    assert code == 2


def main_with(store: Records, repo: Path) -> int:
    """The command on these records with the checkout of another place."""

    class Mixed(Kept):
        repo = property(lambda self: repo)
        store = property(lambda self: store)

    return run_command(Mixed(repo.parent), LATER, "--delete")


def move_tag(place: Kept, cycle: int, commit: str) -> None:
    tag = f"cycle-{cycle:02d}-lock"
    git(place.repo, "tag", "-f", tag, commit)
    git(place.repo, "push", "-qf", "origin", tag)


def with_other_parent(place: Kept, tag: str, *parents: str) -> str:
    """A commit with the files of this tag on other parents."""
    given = [text for parent in parents for text in ("-p", parent)]
    return git(place.repo, "commit-tree", f"{tag}^{{tree}}", *given, "-m", "Lock").strip()


@pytest.mark.parametrize("parents", [("HEAD",), ("cycle-01-lock^", "HEAD"), ()])
def test_a_lock_on_another_commit_is_refused(parents: tuple[str, ...], kept: Kept) -> None:
    """The files of the tag are right, lock.md too."""
    move_tag(kept, 1, with_other_parent(kept, "cycle-01-lock", *parents))
    refused(kept, "cycle.1|cycle-01")


def stopped_after_its_push(place: Kept) -> Path:
    commit = git(place.repo, "rev-parse", "cycle-02-lock").strip()
    locks = place.store.root / "locks"
    shutil.rmtree(place.store.root / "counts/cycle-02")
    pending = locks / f"cycle-02.pending-{commit}"
    (locks / "cycle-02").rename(pending)
    return pending


@pytest.mark.parametrize("finished", [True, False])
def test_a_record_that_is_not_the_public_one_is_refused(finished: bool, kept: Kept) -> None:
    folder = kept.store.root / "locks/cycle-02" if finished else stopped_after_its_push(kept)
    path = folder / "lock.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"commit": "d" * 40}, indent=2))
    refused(kept, "does not match cycles/02/lock.md")


def test_a_result_that_no_logged_run_has_is_refused(scored_place: ScorePlace) -> None:
    now = lambda: at(date(2027, 4, 20), hour=12)  # noqa: E731
    before = read_retention(scored_place.records, scored_place.repo, clock=now)[1]
    assert before.kept
    [public] = (scored_place.records / "scores/cycle-01").rglob("score.json")
    public.write_bytes(public.read_bytes() + b"\n")
    with pytest.raises(OpenEvalError, match="does not have the run that gave the result"):
        read_retention(scored_place.records, scored_place.repo, clock=now)


# A record that another command writes in the meantime.


@pytest.mark.parametrize(
    "write",
    [
        lambda place: place.run(2, WEEKLY, LATER),
        lambda place: place.count(2, WEEKLY, LATER),
    ],
    ids=["a run", "a count"],
)
def test_an_export_that_was_read_in_the_meantime_is_not_deleted(
    write: Callable[[Kept], object],
    kept: Kept,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    real, calls = retention.read_retention, []

    def read(*args: object, **given: object) -> object:
        found = real(*args, **given)
        if not calls:
            write(kept)
        calls.append(1)
        return found

    monkeypatch.setattr(retention, "read_retention", read)
    assert run_command(kept, LATER, "--delete") == 2
    assert WEEKLY.data_version in kept.store.exports()
    assert kept.store.deletions(WEEKLY.data_version) == []
    assert WEEKLY.data_version in capsys.readouterr().err


# The day of an export that was deleted, in part or whole.

_ROWS = export_csv(export_row(40))
OLD = date(2027, 5, 3)
LONG_READ = Export(
    _ROWS, counts_json(_ROWS, (date(2027, 3, 2), date(2027, 3, 12)), at(OLD, hour=12))
)
# A Monday in the last week before 18 months after OLD, on which nothing else is due by them.
STOPPED = date(2028, 10, 30)
WEEK = timedelta(days=7)


@pytest.fixture
def long_read(kept: Kept) -> Kept:
    """An export of OLD, which cycle 2 read weeks later and still needs."""
    read_on = OLD + timedelta(days=42)
    kept.run(2, LONG_READ, read_on)
    # Else the day on which a test runs would be that of a new reading.
    kept.written_on(LONG_READ, read_on)
    return kept


def due(place: Kept, today: date) -> Deletion | None:
    version = LONG_READ.data_version
    return next((one for one in place.read(today).due if one.data_version == version), None)


def stop_after_the_counts(place: Kept, deletion: Deletion) -> None:
    real = Path.unlink

    def stop(path: Path, missing_ok: bool = False) -> None:
        real(path, missing_ok)
        if path.name.startswith("window_counts-"):
            raise KeyboardInterrupt

    with pytest.MonkeyPatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "unlink", stop)
        place.store.delete_export(deletion)
    assert place.store.exports()[deletion.data_version] == {"matches.csv"}


@pytest.mark.parametrize("later", [1, 7, 20])
def test_a_deletion_that_stopped_is_due_on_every_later_day(later: int, long_read: Kept) -> None:
    first = due(long_read, STOPPED)
    assert first is not None and first.rule == "eighteen-months"
    stop_after_the_counts(long_read, first)
    again = due(long_read, STOPPED + timedelta(days=later))
    assert again is not None
    assert (again.first_day, again.rule) == (OLD, "eighteen-months")


def test_an_export_that_is_read_again_after_its_deletion_starts_anew(long_read: Kept) -> None:
    long_read.store.delete_export(due(long_read, STOPPED))
    assert LONG_READ.data_version not in long_read.store.exports()
    again = STOPPED + WEEK
    long_read.count(2, Export(LONG_READ.matches), again)
    assert due(long_read, again) is None
    limit = month_limit(again)
    assert due(long_read, limit - WEEK) is None
    found = due(long_read, limit - timedelta(days=6))
    assert (found.first_day, found.rule) == (again, "eighteen-months")


def test_a_reading_on_the_day_of_the_deletion_is_a_new_one(long_read: Kept) -> None:
    """The deletion was at noon, and the run an hour later on a new export of the same matches."""
    long_read.store.delete_export(due(long_read, STOPPED))
    counts = counts_json(_ROWS, (date(2027, 3, 2), date(2027, 3, 12)), at(STOPPED, hour=12))
    long_read.run(2, Export(_ROWS, counts), STOPPED)
    assert due(long_read, STOPPED + timedelta(days=1)) is None


def test_the_same_export_read_again_after_a_deletion_that_stopped(long_read: Kept) -> None:
    """What was left of it is then the export of the new count."""
    stop_after_the_counts(long_read, due(long_read, STOPPED))
    again = STOPPED + WEEK
    long_read.count(2, Export(LONG_READ.matches), again)
    assert due(long_read, again) is None
    limit = month_limit(again)
    assert due(long_read, limit - WEEK) is None
    assert due(long_read, limit - timedelta(days=6)).first_day == again


# What no record can date.


def test_the_history_of_a_lock_that_stopped_at_once_is_named(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = kept.store.root / "locks" / f"cycle-03.pending-{'b' * 40}"
    folder.mkdir()
    (folder / "history.csv").write_bytes(b"history")
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert str(folder) in error and "lock again" in error and "by hand" in error
    assert (folder / "history.csv").is_file()
    assert WEEKLY.data_version not in kept.store.exports()


def test_the_rest_of_an_export_that_nothing_names_stops_no_other(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = kept.store.export_folder("0123456789ab")
    folder.mkdir()
    (folder / "window_counts-0123456789ab.json").write_text("{}")
    os.utime(folder / "window_counts-0123456789ab.json", (0, 0))
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert str(folder) in error and "by hand" in error
    assert len(list(folder.iterdir())) == 1
    assert WEEKLY.data_version not in kept.store.exports()


def test_a_scoring_export_that_no_run_names_stays(kept: Kept) -> None:
    """The disk of the score runs may be away, and no public file says that there was one."""
    kept.publish({"cycles/01/report.md": None}, REPORTED)
    git(kept.repo, "push", "-q", "origin", ":refs/tags/cycle-01-score")
    shutil.rmtree(kept.store.root / "scores")
    [why] = [
        one.reason for one in kept.read(LATER).kept if one.data_version == SCORING.data_version
    ]
    assert "no score run names" in why
    limit = month_limit(date(2027, 4, 12))
    versions = {one.data_version: one.rule for one in kept.read(limit).due}
    assert versions[SCORING.data_version] == "eighteen-months"
    assert AT_SECOND_LOCK.data_version in versions


def test_the_list_says_which_day_it_goes_by(kept: Kept, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_command(kept, LATER) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert f"{LATER}" in first and "UTC" in first


def test_chain_counts_that_came_back_after_a_deletion_that_stopped_are_still_old(
    long_read: Kept,
) -> None:
    """Their exported_at says when the export was made, whenever it is read."""
    stop_after_the_counts(long_read, due(long_read, STOPPED))
    long_read.store.keep_export(LONG_READ)
    again = STOPPED + WEEK
    for path in long_read.store.counts_of(LONG_READ.data_version):
        os.utime(path, (at(again).timestamp(),) * 2)
    found = due(long_read, again)
    assert (found.first_day, found.rule) == (OLD, "eighteen-months")


def test_an_export_whose_files_were_taken_out_by_hand_stops_nothing(kept: Kept) -> None:
    """Its folder is still there, as cycles/README.md asks, and so is what was made from it."""
    for path in kept.store.export_folder(SCORING.data_version).iterdir():
        path.unlink()
    assert run_command(kept, LATER, "--delete") == 0
    assert WEEKLY.data_version not in kept.store.exports()
