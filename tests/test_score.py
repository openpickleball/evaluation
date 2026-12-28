# SPDX-License-Identifier: AGPL-3.0-or-later
"""The locked run of a cycle with no candidate, from the list of submitters to the report."""

import csv
import hashlib
import io
import re
import stat
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git, match_id
from lock_repo import FakeClock, Place
from open_evaluation import score
from open_evaluation.engine_run import parse_predictions
from open_evaluation.publish import IdentifierError
from open_evaluation.score import Scored, SubmittersListed
from open_evaluation.score_sources import ScoreError
from score_repo import (
    BRANCH,
    DUE,
    HISTORY,
    LATE,
    LATER,
    LOCK_TAG,
    MAIN,
    NOW,
    SCORE_TAG,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
    build_scoring,
)
from test_release import RELEASE

SCORED = 24  # the doubles matches of the window with side-out scoring


def files_of(place: ScorePlace, run: int, cycle: int = 1) -> set[str]:
    folder = place.store.run_folder(cycle, run)
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


# The look at the submitters.


def test_without_a_submitter_check_only_the_list_is_written(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def compute(*args: object, **options: object) -> None:
        raise AssertionError("a prediction was computed")

    monkeypatch.setattr(score, "build_cycle_data", compute)
    before = scoring.state()
    listed = scoring.score(submitter_check=None)
    after = scoring.state()
    assert isinstance(listed, SubmittersListed)
    assert {k: after[k] for k in after if k != "records"} == {
        k: before[k] for k in before if k != "records"
    }
    assert files_of(scoring, 1) == {"run.json", "submitters.csv"}
    rows = list(csv.DictReader(io.StringIO(listed.path.read_text())))
    assert sum(int(row["matches"]) for row in rows) == len(WINDOW)
    [run] = scoring.runs().values()
    assert (run.kind, run.submitter_check, run.reason) == ("submitters", None, None)


# The locked run.


def test_a_score_reaches_the_remote_as_a_branch_and_a_tag(scoring: ScorePlace) -> None:
    before, refs = scoring.state(), scoring.remote()
    scored = scoring.score()
    after = scoring.remote()
    assert isinstance(scored, Scored)
    new = {name: commit for name, commit in after.items() if name not in refs}
    assert new.keys() == {BRANCH, SCORE_TAG}
    assert len(set(new.values())) == 1
    assert refs.items() <= after.items()
    # One commit on main, which adds one file.
    commit = new[SCORE_TAG]
    assert git(scoring.origin, "rev-parse", f"{commit}^").strip() == refs[MAIN]
    changed = git(scoring.origin, "diff", "--name-status", refs[MAIN], commit)
    assert changed.split() == ["A", "cycles/01/score.json"]
    assert "Signed-off-by: Test Maintainer" in git(scoring.origin, "log", "-1", commit)
    # The checkout is as it was. It has one more branch, and git noted where origin's is.
    state = scoring.state()
    assert {k: state[k] for k in ("HEAD", "status", "index")} == {
        k: before[k] for k in ("HEAD", "status", "index")
    }
    added = set(state["refs"].splitlines()) - set(before["refs"].splitlines())
    tracked = BRANCH.replace("heads", "remotes/origin")
    assert {line.split("\t")[1] for line in added} == {BRANCH, tracked}


def test_no_tag_of_the_checkout_follows_the_push(scoring: ScorePlace) -> None:
    git(scoring.repo, "config", "push.followTags", "true")
    git(scoring.repo, "tag", "-a", "-m", "A private note", "mine", scoring.remote()[MAIN])
    refs = scoring.remote()
    scoring.score()
    assert scoring.remote().keys() - refs.keys() == {BRANCH, SCORE_TAG}


def test_the_public_record_says_what_was_scored(scoring: ScorePlace) -> None:
    decided = NOW + timedelta(minutes=5, microseconds=7)
    clock = FakeClock(NOW, on_call=2, then=decided)
    scored = scoring.score(clock=clock)
    record = scoring.public_record()
    assert record == scored.record
    assert record.lock_commit == scoring.remote()[LOCK_TAG]
    assert record.decided_at == decided.replace(microsecond=0)
    assert record.matches_sha256 == scoring.runs()[1].matches_sha256
    assert (record.scored_matches, record.criteria) == (SCORED, ())
    assert (record.outcome, record.ship) == ("no_candidate", None)
    assert record.locked_release.engine_version == RELEASE.engine_version


def test_the_report_waits_on_a_local_branch(scoring: ScorePlace) -> None:
    scored = scoring.score()
    tag = scoring.remote()[SCORE_TAG]
    assert git(scoring.repo, "rev-parse", BRANCH).strip() == scored.commit
    assert git(scoring.repo, "rev-parse", f"{BRANCH}^").strip() == tag
    changed = git(scoring.repo, "diff", "--name-status", tag, BRANCH).splitlines()
    names = {line.removeprefix("A\tcycles/01/") for line in changed}
    record = scoring.public_record()
    assert names == record.files.keys()
    assert {"report.md", "rows.csv"} <= names
    for name, digest in record.files.items():
        assert hashlib.sha256(scoring.report(BRANCH, name).encode()).hexdigest() == digest
    # The person who read it pushes it over the branch of the score.
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    assert scoring.remote()[BRANCH] == scored.commit


def test_the_report_names_the_deviations_that_the_records_show(scoring: ScorePlace) -> None:
    # Besides the cancelled match, one more of the history is gone, and the late one is new.
    scoring.write_export(
        (*HISTORY[1:], LATE, *WINDOW),
        exported_at=DUE + timedelta(minutes=30),
        expiry_runs=[],
    )
    [count] = (scoring.records / "counts/cycle-01").iterdir()
    text = count.read_text()
    count.write_text(text.replace('"missed_mondays": []', '"missed_mondays": ["2027-03-08"]'))
    text = scoring.report(scoring.score().commit)
    assert "History matches since the lock: 1 added and 2 removed" in text
    assert "Missed Monday counts: 1 (2027-03-08)" in text
    assert "Late export: it was due at 2027-04-13 12:00 UTC and made at 2027-04-13 12:30" in text
    assert "did not run on 2027-04-12, 2027-04-13" in text
    assert "the standard plan" in text
    assert "This is the first cycle" in text
    assert "There is no earlier window to look back at." in text


def test_an_export_in_its_own_minute_is_not_late(scoring: ScorePlace) -> None:
    scoring.write_export(exported_at=DUE + timedelta(seconds=59))
    assert "Late export" not in scoring.report(scoring.score().commit)


def test_no_public_file_holds_a_code(scoring: ScorePlace) -> None:
    scored = scoring.score()
    for name in ("score.json", *scoring.public_record().files):
        text = scoring.report(scored.commit, name)
        assert not re.search("[PMEC]-TEST|S-invented", text)


def test_the_run_folder_holds_the_private_files(scoring: ScorePlace) -> None:
    scored = scoring.score()
    names = files_of(scoring, scored.run)
    public = {f"report/{name}" for name in ("score.json", *scoring.public_record().files)}
    assert names == public | {
        "run.json",
        "break-totals.json",
        "submitters.csv",
        "predictions-locked.csv",
        "published-sets.json",
    }
    data = scoring.store.run_file(1, scored.run, "predictions-locked.csv")
    found = parse_predictions(data).keys()
    # No rally or singles match was predicted.
    assert len(found) == SCORED
    assert match_id(201) in found
    assert match_id(1) not in found
    mode = scoring.store.run_folder(1, scored.run).stat().st_mode
    assert stat.S_IMODE(mode) == 0o700
    run = scoring.runs()[scored.run]
    assert (run.kind, run.submitter_check) == ("locked", "nothing-found")


def test_the_run_is_logged_before_anything_is_computed(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **options: object) -> None:
        assert scoring.runs()[2].kind == "locked"
        raise ScoreError("it failed")

    before = scoring.state()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="it failed"):
        patch.setattr(score, "build_cycle_data", fail)
        scoring.score()
    state = scoring.state()
    assert {k: state[k] for k in state if k != "records"} == {
        k: before[k] for k in before if k != "records"
    }
    # The failed run stays in the log, and the report of the next one names it.
    text = scoring.report(scoring.score().commit)
    assert "Run 2, 2027-04-13 13:00 UTC: a run on what the lock fixed" in text


def test_no_match_after_the_stop_changes_a_number(scoring: ScorePlace, tmp_path: Path) -> None:
    scored = scoring.score()
    first = {name: scoring.report(scored.commit, name) for name in ("rows.csv", "information.csv")}
    after = WINDOW[0] | {"match_id": match_id(999), "played_on": "2027-03-13"}
    scoring.write_export((*HISTORY, LATE, *WINDOW, after))
    result = scoring.score(deviation="Other rows after the stop.")
    for name, text in first.items():
        again = scoring.report(result.commit, name, "cycles/01/deviation-1")
        # Only the official report has the running totals over the cycles.
        text = "".join(
            line
            for line in text.splitlines(keepends=True)
            if not line.startswith("locked,break_total,")
        )
        assert again.replace("deviation 1,", "locked,") == text


# Guards at the moment of the decision.


@pytest.mark.parametrize("what", ["main", "lock", "score"])
def test_a_remote_that_moved_meanwhile_stops_the_push(what: str, scoring: ScorePlace) -> None:
    def move() -> None:
        if what == "main":
            scoring.merge({"new.txt": "x"}, pull=False)
        else:
            tag = f"refs/tags/cycle-0{3 if what == 'lock' else 1}-{what}"
            git(scoring.origin, "update-ref", tag, MAIN)

    with pytest.raises(ScoreError, match="origin while the score ran.*Run score again"):
        scoring.score(clock=FakeClock(NOW, on_call=2, action=move))
    assert BRANCH not in scoring.remote()
    assert BRANCH not in scoring.state()["refs"]


def test_a_package_that_changed_meanwhile_stops_the_run(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = scoring.remote()
    monkeypatch.setattr(score, "running_package", lambda: None)
    with pytest.raises(ScoreError, match="package changed while"):
        scoring.score()
    assert scoring.remote() == before


# The second cycle.


def test_the_next_cycle_looks_back_at_the_window_before_it(scoring: ScorePlace) -> None:
    first = scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(scoring)
    second = scoring.score(2, clock=FakeClock(LATER))
    text = scoring.report(second.commit, folder="cycles/02")
    assert (
        "The window of cycle 01 since its export: 1 of its matches no longer count and 2 count "
        "only now" in text
    )
    assert "No commit touched the method or the code." in text
    assert first.record.matches_sha256 != second.record.matches_sha256


def test_the_commits_between_two_locks_that_touched_the_method_are_named(
    lock_template: Place, tmp_path: Path
) -> None:
    method = (lock_template.repo / "METHOD.md").read_text() + "One more line.\n"
    place = build_scoring(lock_template, tmp_path, between={"METHOD.md": method, "new.txt": "x"})
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    text = place.report(place.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    assert "The method (`METHOD.md`): changed" in text
    assert "The evaluation code (`src/open_evaluation/`): not changed" in text
    merged = git(place.repo, "log", "--format=%h", "--grep=Merge something", "main").strip()
    assert f"Commits that touched the method or the code: `{merged}`." in text


def test_the_reason_of_a_late_lock_is_in_the_report(lock_template: Place, tmp_path: Path) -> None:
    place = build_scoring(lock_template, tmp_path, late_reason="The maintainer was ill.")
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    text = place.report(place.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    assert "Late lock: the count of 2027-03-14 ended the previous cycle" in text
    assert "Reason: The maintainer was ill." in text


def test_a_code_that_only_the_previous_export_holds_is_found(scoring: ScorePlace) -> None:
    scoring.write_export((*HISTORY, LATE, *WINDOW, after_the_stop(9100)))
    scoring.score()
    add_third_lock(scoring)
    (scoring.repo / "METHOD.md").write_text("Another method.\n")
    git(scoring.repo, "commit", "-qam", "Change the method")
    with pytest.raises(IdentifierError, match="the reason of this run: holds 1 code"):
        scoring.score(2, clock=FakeClock(LATER), deviation=f"Because of {match_id(9100)}.")
