# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a score refuses before it computes anything. Each refusal leaves everything as it was."""

import json
import tempfile
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta

import pytest

from conftest import git, match_id, player, withheld_row
from lock_repo import FakeClock
from open_evaluation import OpenEvalError, score
from open_evaluation.dataset import InputError
from open_evaluation.lock_record import LockRecord
from open_evaluation.paths import PrivatePathError
from open_evaluation.publish import IdentifierError
from open_evaluation.records import RecordsError
from open_evaluation.release import EngineMismatchError, ReleaseFileError, read_release
from open_evaluation.releases import ReleasesError
from open_evaluation.score_sources import ScoreError
from open_evaluation.source import Package
from open_evaluation.terms import ForbiddenTermError, MissingHashListError
from open_evaluation.typed_json import decode, encode
from open_evaluation.window_counts import WindowCountsError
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
)
from test_releases import SHIPPED, release_text
from test_releases import score as publish_score

type Refused = Callable[..., pytest.ExceptionInfo[OpenEvalError]]


@pytest.fixture
def refused(scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> Refused:
    """Score, and check that it is refused with this reason, uncomputed and with no change."""

    def compute(*args: object, **options: object) -> None:
        raise AssertionError("a prediction was computed")

    monkeypatch.setattr(score, "build_cycle_data", compute)

    def check(
        reason: str, error: type[OpenEvalError] = ScoreError, **options: object
    ) -> pytest.ExceptionInfo[OpenEvalError]:
        before = scoring.state()
        with pytest.raises(error, match=reason) as found:
            scoring.score(**options)
        assert scoring.state() == before
        return found

    return check


def change_lock(place: ScorePlace, cycle: int, **changes: object) -> None:
    """Change the private record of a lock, as an edit by hand would."""
    path = place.records / f"locks/cycle-{cycle:02d}/lock.json"
    path.write_bytes(encode(replace(decode(LockRecord, path.read_bytes()), **changes)))


# Folders, the checkout and the remote.


@pytest.mark.parametrize("name", ["METHOD.md", "new.txt"])
def test_a_checkout_with_changes_is_refused(
    name: str, scoring: ScorePlace, refused: Refused
) -> None:
    (scoring.repo / name).write_text("changed")
    refused("uncommitted changes")


def test_a_remote_with_two_addresses_is_refused(scoring: ScorePlace) -> None:
    other = scoring.folder / "elsewhere.git"
    git(scoring.repo, "remote", "set-url", "--push", "origin", str(other))
    with pytest.raises(ScoreError, match="one address"):
        score.run_score(scoring.repo, scoring.data, scoring.records, 1, clock=FakeClock(NOW))


def test_a_temporary_folder_in_a_checkout_is_refused(
    scoring: ScorePlace, refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(scoring.repo))
    refused("TMPDIR")


def test_records_in_a_checkout_are_refused(scoring: ScorePlace) -> None:
    with pytest.raises(PrivatePathError):
        score.run_score(scoring.repo, scoring.data, scoring.repo / "records", 1)
    assert not (scoring.repo / "records").exists()


# The locks.


def test_a_cycle_that_is_not_locked_is_refused(refused: Refused) -> None:
    for cycle in (0, 3):
        refused(f"cycle {cycle} is not locked", cycle=cycle)


def test_a_cycle_whose_next_one_is_not_locked_is_refused(refused: Refused) -> None:
    refused("cycle 2 has no stopping date", cycle=2)


def test_a_cycle_that_ended_without_the_next_lock_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    add_third_lock(scoring)
    git(scoring.origin, "update-ref", "-d", "refs/tags/cycle-03-lock")
    refused("cycle 3 is not locked", cycle=2, clock=FakeClock(LATER))


@pytest.mark.parametrize("cycle", [1, 2])
def test_a_private_lock_that_is_not_the_public_one_is_refused(
    cycle: int, scoring: ScorePlace, refused: Refused
) -> None:
    change_lock(scoring, cycle, rows_after_lock_date=99)
    refused(f"cycles/0{cycle}/lock.md")


@pytest.mark.parametrize("cycle", [1, 2])
def test_a_missing_private_lock_is_refused(
    cycle: int, scoring: ScorePlace, refused: Refused
) -> None:
    (scoring.records / f"locks/cycle-0{cycle}/lock.json").unlink()
    refused(f"no lock record of cycle {cycle}", RecordsError)


@pytest.mark.parametrize("name", ["cycle-01-lock-r1", "cycle-02-lock-r3"])
def test_a_corrected_lock_is_refused(name: str, scoring: ScorePlace, refused: Refused) -> None:
    git(scoring.origin, "update-ref", f"refs/tags/{name}", MAIN)
    refused(f"{name}.*cannot read")


def test_a_stop_that_is_not_the_last_counts_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    [path] = (scoring.records / "counts/cycle-01").iterdir()
    path.write_text(path.read_text().replace("2027-03-12", "2027-03-11"))
    refused("last count")


def test_a_history_that_is_not_the_locked_one_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    path = scoring.records / "locks/cycle-01/history.csv"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:-1]))
    refused("history")


# Time.


@pytest.mark.parametrize("options", [{}, {"deviation": "Why."}, {"submitter_check": None}])
def test_any_run_before_noon_of_export_day_is_refused(
    options: dict[str, object], refused: Refused
) -> None:
    early = DUE - timedelta(seconds=1)
    refused("2027-04-13 12:00 UTC", clock=FakeClock(early), **options)


def test_a_clock_without_a_zone_is_refused(refused: Refused) -> None:
    refused("time zone", clock=FakeClock(NOW.replace(tzinfo=None)))


def test_an_export_made_before_its_time_is_refused(scoring: ScorePlace, refused: Refused) -> None:
    scoring.write_export(exported_at=DUE - timedelta(seconds=1))
    refused("exported_at.*before")


@pytest.mark.parametrize(
    "exported_at", [NOW + timedelta(seconds=1), datetime(9999, 12, 31, 23, 59, tzinfo=UTC)]
)
def test_an_export_from_the_future_is_refused(
    exported_at: datetime, scoring: ScorePlace, refused: Refused
) -> None:
    scoring.write_export(exported_at=exported_at)
    refused("exported_at.*after")


# What the lock fixed.


def test_a_run_on_main_is_refused_with_advice(scoring: ScorePlace, refused: Refused) -> None:
    scoring.to_main()
    refused("check out the tag cycle-01-lock")


def test_a_deviation_is_refused_while_nothing_differs(
    scoring: ScorePlace, refused: Refused
) -> None:
    refused("nothing differs", deviation="Why.")
    # It does not matter where the checkout is.
    scoring.to_main()
    refused("nothing differs", deviation="Why.", submitter_check=None)


def test_a_deviation_needs_a_reason(scoring: ScorePlace, refused: Refused) -> None:
    scoring.merge({"METHOD.md": "Another method.\n"}, pull=False)
    scoring.to_main()
    refused("reason", deviation=" ")


@pytest.mark.parametrize("name", ["METHOD.md", "cycles/01/plan.md", "cycles/01/cycle.json"])
def test_a_changed_file_is_named_and_refused(
    name: str, scoring: ScorePlace, refused: Refused
) -> None:
    text = (scoring.repo / name).read_text()
    changed = json.dumps(json.loads(text)) if name.endswith("json") else text + "More.\n"
    (scoring.repo / name).write_text(changed)
    git(scoring.repo, "commit", "-qam", "Change what the lock fixed")
    found = refused("check out the tag cycle-01-lock")
    assert name in str(found.value)
    assert "release.json" not in str(found.value)


def test_a_commit_without_the_plan_is_refused(scoring: ScorePlace, refused: Refused) -> None:
    git(scoring.repo, "switch", "-q", "--detach", f"{LOCK_TAG}~2")
    for options in ({}, {"deviation": "Why."}):
        refused("no cycles/01/plan.md.*cycle-01-lock", **options)


def test_a_running_package_that_is_not_the_checked_out_one_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.score_sources.running_package", lambda: Package("1", "2"))
    for options in ({}, {"deviation": "Why."}):
        refused("running package", **options)


def test_an_engine_that_is_not_the_commits_release_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    release = replace(read_release(scoring.repo / "release.json"), engine_version="1.0.1")
    (scoring.repo / "release.json").write_text(release_text(release))
    git(scoring.repo, "commit", "-qam", "Move the pin")
    refused("installed engine", EngineMismatchError, deviation="Why.")


def test_an_engine_whose_files_are_not_the_locked_ones_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.release._checked_files", lambda: "0" * 64)
    refused("locked release.*installed_files_sha256")


def test_no_hash_list_is_refused(scoring: ScorePlace, refused: Refused) -> None:
    git(scoring.repo, "rm", "-q", "checks/forbidden-terms.sha256")
    git(scoring.repo, "commit", "-qm", "Remove the list")
    refused("hash list", MissingHashListError, deviation="Why.")


def test_a_wheel_for_a_cycle_without_an_engine_candidate_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    refused("--candidate-wheel", candidate_wheel=scoring.folder / "engine.whl")


# Other cycles.


def test_a_cycle_waits_for_the_result_of_the_one_before(
    scoring: ScorePlace, refused: Refused
) -> None:
    add_third_lock(scoring)
    options = {"cycle": 2, "clock": FakeClock(LATER)}
    refused("cycle 1 has no result", **options)
    refused("cycle 1 has no result", **options, submitter_check=None)


def test_a_deviation_report_on_main_stands_for_the_result_of_the_cycle_before(
    scoring: ScorePlace,
) -> None:
    add_third_lock(scoring)
    scoring.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    text = scoring.report(scoring.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    assert "The window of the previous cycle was not compared" in text


def test_a_release_on_main_that_cannot_be_read_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    scoring.merge({"release.json": "{}\n"}, pull=False)
    refused("release.json in commit", ReleaseFileError)


def test_no_window_is_scored_while_a_ship_is_not_merged(
    scoring: ScorePlace, refused: Refused
) -> None:
    add_third_lock(scoring)
    publish_score(scoring, replace(SHIPPED, cycle=1))
    for more in ({}, {"submitter_check": None}, {"deviation": "Why."}):
        refused("ship.*cycle 1.*not merged", cycle=2, clock=FakeClock(LATER), **more)


def test_a_score_tag_without_a_valid_record_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    git(scoring.origin, "update-ref", "refs/tags/cycle-07-score", MAIN)
    refused("cycle-07-score", ReleasesError)


def test_a_result_without_its_run_on_this_machine_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    publish_score(scoring, replace(SHIPPED, cycle=1))
    assert SCORE_TAG in scoring.remote()
    refused("cycle 1 already has its result.*--deviation")


@pytest.mark.parametrize("where", ["origin", "repo"])
def test_a_score_branch_without_a_result_is_refused(
    where: str, scoring: ScorePlace, refused: Refused
) -> None:
    git(getattr(scoring, where), "update-ref", BRANCH, MAIN)
    refused("branch score/cycle-01")


@pytest.mark.parametrize("name", ["score.json", "report.md"])
def test_a_result_on_main_without_its_tag_is_refused(
    name: str, scoring: ScorePlace, refused: Refused
) -> None:
    scoring.merge({f"cycles/01/{name}": "{}\n"}, pull=False)
    refused(f"main already has cycles/01/{name}")


# The export.


@pytest.mark.parametrize("name", ["withheld.csv", "window_counts.json"])
def test_an_export_without_all_its_files_is_refused(
    name: str, scoring: ScorePlace, refused: Refused
) -> None:
    (scoring.data / name).unlink()
    refused(name, RecordsError)


def test_an_export_that_cannot_be_read_is_not_logged(scoring: ScorePlace, refused: Refused) -> None:
    scoring.write_export((*HISTORY, WINDOW[0] | {"games": "x"}))
    refused("games", InputError)


def test_counts_of_another_window_are_refused(scoring: ScorePlace, refused: Refused) -> None:
    scoring.write_export(stopping_date="2027-03-11")
    refused("stopping_date", WindowCountsError)


@pytest.mark.parametrize("change", ["matches", "withheld", "counts"])
def test_only_the_export_of_the_first_logged_run_is_used(
    change: str, scoring: ScorePlace, refused: Refused
) -> None:
    scoring.score(submitter_check=None)
    first = scoring.runs()[1]
    if change == "matches":
        scoring.write_export((*HISTORY, *WINDOW))
    elif change == "withheld":
        scoring.write_export(withheld=[withheld_row(9001, 9001)])
    else:
        scoring.write_export(corrected_window_chains=7)
    for options in ({}, {"submitter_check": None}):
        message = str(refused("another export", **options).value)
        for name in (
            f"exports/{first.data_version}",
            "matches.csv",
            f"withheld-{first.withheld_sha256[:12]}.csv",
            f"window_counts-{first.counts_sha256[:12]}.json",
        ):
            assert name in message


# Text from outside that no public file may hold.


@pytest.mark.parametrize("code", [player(1), match_id(101), match_id(9001), match_id(90)])
def test_a_code_in_a_reason_is_refused(code: str, scoring: ScorePlace, refused: Refused) -> None:
    # Match 90 is in the lock's history only, and match 9001 is withheld.
    git(scoring.repo, "commit", "-q", "--allow-empty", "-m", "Nothing")
    (scoring.repo / "METHOD.md").write_text("Another method.\n")
    git(scoring.repo, "commit", "-qam", "Change the method")
    refused("reason.*1 code", IdentifierError, deviation=f"The match {code.lower()} was wrong.")


def test_a_forbidden_term_in_a_reason_is_refused(scoring: ScorePlace, refused: Refused) -> None:
    (scoring.repo / "METHOD.md").write_text("Another method.\n")
    git(scoring.repo, "commit", "-qam", "Change the method")
    refused("reason", ForbiddenTermError, deviation="Zebra crossing.")


def test_a_code_in_the_reason_of_a_late_lock_is_refused(
    scoring: ScorePlace, refused: Refused
) -> None:
    # lock.md does not show the reason, so only this check can find it.
    change_lock(scoring, 1, late_reason=f"{player(3)} was ill.")
    refused("late lock.*1 code", IdentifierError)


def test_the_lock_records_of_the_template_are_as_the_tests_say(scoring: ScorePlace) -> None:
    lock = decode(LockRecord, scoring.store.lock(1))
    assert (lock.cycle, str(lock.lock_date), lock.history.matches) == (1, "2027-03-01", 21)
    assert LATE["match_id"] not in scoring.store.history(1).decode()
    assert asdict(lock.locked_release)["version"] == "1.0.0"
