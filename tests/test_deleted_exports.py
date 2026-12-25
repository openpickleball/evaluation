# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the commands say and do once a rule had an export deleted.

A deletion with a record is told by its day and rule. An export that is gone without one
stops a score, as before.
"""

import hashlib
import shutil
from datetime import date, datetime

import pytest

from conftest import csv_bytes, git
from lock_repo import FakeClock, at
from open_evaluation.cli import main
from open_evaluation.engine_release import (
    EngineReleaseError,
    EngineReleaseRecord,
    check_engine_release,
)
from open_evaluation.held_exports import read_held
from open_evaluation.lock_correction import lock_in_force
from open_evaluation.records import Deletion, Export, RecordsError, Rule
from open_evaluation.score_sources import ScoreError
from score_repo import HISTORY, LATE, LATER, WINDOW, ScorePlace, add_third_lock, after_the_stop
from test_engine_release import engine_template, evidence, evidence_template, installed

__all__ = ["engine_template", "evidence", "evidence_template", "installed"]  # fixtures

DAY = date(2028, 8, 28)
TOLD = "was deleted on 2028-08-28"


def delete(place: ScorePlace, version: str, rule: Rule) -> None:
    """Delete an export with all that was made from it, as delete-exports does."""
    store = place.store
    folders = [
        store.lock_folder(cycle)
        for cycle in store.locked_cycles()
        if locked_version(place, cycle) == version
    ]
    folders += [
        store.run_folder(cycle, number)
        for cycle in store.cycles()
        for number, run in place.runs(cycle).items()
        if run.data_version == version
    ]
    made = [path for folder in folders for path in store.made_from(folder)]
    kept = sorted(store.exports()[version], key=lambda name: (name == "matches.csv", name))
    files = [*made, *(store.export_folder(version) / name for name in kept)]
    names = tuple(path.relative_to(store.root).as_posix() for path in files)
    digest = hashlib.sha256((store.export_folder(version) / "matches.csv").read_bytes()).hexdigest()
    store.delete_export(Deletion(version, digest, date(2027, 3, 1), at(DAY), rule, names))


def locked_version(place: ScorePlace, cycle: int = 1) -> str:
    return lock_in_force(place.store, cycle).data_version


# A score.


def test_a_score_says_that_the_history_was_not_compared(scoring: ScorePlace) -> None:
    delete(scoring, locked_version(scoring), "eighteen-months")
    assert not (scoring.records / "locks/cycle-01/history.csv").exists()
    text = " ".join(scoring.report(scoring.score().commit).split())
    assert (
        "The history matches added or removed since the lock were not counted, because the export "
        "of the lock and the history made from it were deleted: no export is kept more than 18 "
        "months (`METHOD.md`, section 14)"
    ) in text
    assert "matches were added" not in text


@pytest.mark.parametrize("name", ["exports/{}/matches.csv", "locks/cycle-01/history.csv"])
def test_a_score_stops_when_a_file_of_the_lock_is_gone_without_a_record(
    name: str, scoring: ScorePlace
) -> None:
    scoring.look()
    (scoring.records / name.format(locked_version(scoring))).unlink()
    before = scoring.state()
    with pytest.raises((RecordsError, ScoreError)):
        scoring.score()
    assert scoring.state() == before


def test_a_score_whose_first_export_was_deleted_names_the_rule(scoring: ScorePlace) -> None:
    scoring.look()
    [first] = scoring.runs().values()
    delete(scoring, first.data_version, "after-report")
    scoring.write_export((*HISTORY, LATE, *WINDOW))
    before = scoring.state()
    with pytest.raises(ScoreError, match=f"{TOLD}.*90 days"):
        scoring.score(submitter_check=None)
    assert scoring.state() == before


def test_the_next_cycle_scores_without_the_exports_of_the_first_lock(
    scored_place: ScorePlace,
) -> None:
    add_third_lock(scored_place)
    delete(scored_place, locked_version(scored_place), "after-report")
    commit = scored_place.score(2, clock=FakeClock(LATER)).commit
    text = scored_place.report(commit, folder="cycles/02")
    # The locks of the two cycles read different exports, and that of cycle 2 is there.
    assert "were not counted, because" not in text


def test_a_score_after_that_of_a_deleted_export_compares_nothing_with_it(
    scored_place: ScorePlace,
) -> None:
    delete(scored_place, scored_place.public_record().data_version, "eighteen-months")
    add_third_lock(scored_place)
    commit = scored_place.score(2, clock=FakeClock(LATER)).commit
    text = scored_place.report(commit, folder="cycles/02")
    assert "The window of the previous cycle was not compared" in text


# check-engine-release.


def last_report(place: ScorePlace, day: date) -> None:
    """Merge the report of cycle 1 on a day, and stand on the pull request again."""
    head = git(place.repo, "rev-parse", "HEAD").strip()
    git(place.repo, "fetch", "-q", "origin")
    git(place.repo, "switch", "-q", "--detach", "origin/main")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{day}T23:30:00+00:00")
        git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge", "score/cycle-01")
    git(place.repo, "push", "-q", "origin", "HEAD:main")
    git(place.repo, "switch", "-q", "--detach", head)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{day}T23:40:00+00:00")
        git(place.repo, "merge", "-q", "--no-ff", "-m", "Update", "origin/main")


def check(place: ScorePlace, now: datetime) -> EngineReleaseRecord:
    place.assert_local()
    return check_engine_release(place.repo, place.records, 1, clock=FakeClock(now))


@pytest.mark.usefixtures("installed")
def test_a_release_is_checked_through_the_90th_day(evidence: ScorePlace) -> None:
    last_report(evidence, date(2027, 4, 14))
    before = evidence.state()
    late = "came onto main on 2027-04-14.*within 90 days.*later cycle"
    with pytest.raises(EngineReleaseError, match=late):
        check(evidence, at(date(2027, 7, 14), 0))
    assert evidence.state() == before
    assert check(evidence, at(date(2027, 7, 13), 23)).cycle == 1


@pytest.mark.usefixtures("installed")
def test_a_release_can_come_before_the_report(evidence: ScorePlace) -> None:
    """The report can be in the same pull request."""
    assert check(evidence, at(date(2029, 1, 1))).cycle == 1


@pytest.mark.usefixtures("installed")
def test_a_shallow_checkout_does_not_say_when_the_report_came(evidence: ScorePlace) -> None:
    last_report(evidence, date(2027, 4, 14))
    tip = git(evidence.repo, "rev-parse", "origin/main").strip()
    (evidence.repo / ".git/shallow").write_text(f"{tip}\n")
    with pytest.raises(Exception, match="shallow"):
        check(evidence, at(date(2027, 7, 13)))


@pytest.mark.usefixtures("installed")
def test_a_release_whose_export_was_deleted_is_told_so(evidence: ScorePlace) -> None:
    delete(evidence, evidence.public_record().data_version, "after-report")
    before = evidence.state()
    with pytest.raises(EngineReleaseError, match=f"{TOLD}.*90 days.*later cycle"):
        check(evidence, at(date(2027, 5, 1)))
    assert evidence.state() == before


# exports.


def test_the_list_tells_deleted_exports_from_missing_ones(
    scoring: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = locked_version(scoring), locked_version(scoring, 2)
    delete(scoring, first, "after-report")
    held = read_held(scoring.store)
    [told] = held.deleted
    assert first in told and TOLD in told and "90 days" in told
    assert held.missing == ()
    shutil.rmtree(scoring.store.export_folder(second))
    # Another one is still there, so the disk is.
    scoring.store.keep_export(Export(csv_bytes(after_the_stop(9100))))
    assert all(second in one for one in read_held(scoring.store).missing)
    assert read_held(scoring.store).missing
    capsys.readouterr()
    assert main(["exports", "--records", str(scoring.records)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.startswith("deleted: ")] == [f"deleted: {told}"]
    assert any("delete-exports" in line for line in lines)


def test_the_list_is_refused_when_no_export_is_there_and_one_should_be(
    scoring: ScorePlace,
) -> None:
    shutil.rmtree(scoring.records / "exports")
    with pytest.raises(RecordsError, match="Is its disk there"):
        read_held(scoring.store)


def test_all_exports_can_be_deleted(scoring: ScorePlace) -> None:
    scoring.delete_exports()
    held = read_held(scoring.store)
    assert (held.exports, held.missing, len(held.deleted)) == ({}, (), 2)
