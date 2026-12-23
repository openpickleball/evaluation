# SPDX-License-Identifier: AGPL-3.0-or-later
import argparse
import hashlib
import json
import stat
import subprocess
from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_id, match_row, player
from lock_repo import FIRST_LOCK, FLAG, TERM, FakeClock, Place, at
from open_evaluation import OpenEvalError, lock
from open_evaluation.candidate import IN_REPOSITORY, CandidateError, InRepository
from open_evaluation.cli import main
from open_evaluation.clock import SessionError
from open_evaluation.cycle_plan import standard_plan
from open_evaluation.lock import LockError
from open_evaluation.lock_record import LockRecord, render_lock
from open_evaluation.paths import GitError
from open_evaluation.predict import predict
from open_evaluation.publish import IdentifierError
from open_evaluation.records import Records
from open_evaluation.release import read_release
from open_evaluation.source import running_package
from open_evaluation.standin import generate
from open_evaluation.terms import ForbiddenTermError, MissingHashListError
from open_evaluation.typed_json import decode
from open_evaluation.window import Stop
from test_candidate import engine_candidate, make_wheel

BRANCH, TAG = "refs/heads/lock/cycle-01", "refs/tags/cycle-01-lock"
SECOND_LOCK = FIRST_LOCK + timedelta(weeks=2)
PLAN, CYCLE_JSON, LOCK_MD = (f"cycles/01/{name}" for name in ("plan.md", "cycle.json", "lock.md"))


def remote_refs(place: Place) -> dict[str, str]:
    lines = git(place.origin, "for-each-ref", "--format=%(refname) %(objectname)").splitlines()
    return dict(line.split(" ") for line in lines)


def show(place: Place, commit: str, name: str) -> bytes:
    command = ["git", "-C", str(place.origin), "show", f"{commit}:{name}"]
    return subprocess.run(command, capture_output=True, check=True).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cycle_json(place: Place, **changes: object) -> str:
    """A valid cycle.json of cycle 1 with no candidate, and the given changes."""
    plan = {
        "cycle": 1,
        "rule": "none",
        "candidate": None,
        "fitted_value": None,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": None,
    }
    return json.dumps(plan | changes)


def in_repository(place: Place, **changes: object) -> dict[str, object]:
    package = running_package()
    return {
        "kind": "in_repository",
        "name": "test",
        "setting": {"w": 0.4},
        "package_version": package.version,
        "package_sha256": package.sha256,
        "built_on": asdict(read_release(place.repo / "release.json")),
    } | changes


def merge_plan(place: Place, **changes: object) -> None:
    place.merge({PLAN: "Our plan.\n", CYCLE_JSON: cycle_json(place, **changes)})


@pytest.fixture
def refused(place: Place) -> Callable[..., pytest.ExceptionInfo[OpenEvalError]]:
    """Lock, and check that it is refused with this reason and that nothing changed."""

    def check(
        reason: str, error: type[OpenEvalError] = LockError, cycle: int = 1, **options: object
    ) -> pytest.ExceptionInfo[OpenEvalError]:
        before = place.state()
        with pytest.raises(error, match=reason) as found:
            place.lock(cycle, **options)
        assert place.state() == before
        return found

    return check


# What a lock makes.


def test_a_lock_reaches_the_remote_as_a_branch_and_a_tag(place: Place) -> None:
    before = place.state()
    base = remote_refs(place)["refs/heads/main"]
    locked = place.lock()
    refs = remote_refs(place)
    assert refs == {"refs/heads/main": base, BRANCH: locked.commit, TAG: locked.commit}
    after = place.state()
    # The checkout has the tag now, and is otherwise as it was.
    assert git(place.repo, "rev-parse", TAG).strip() == locked.commit
    assert {k: after[k] for k in ("head", "branch", "status", "index")} == {
        k: before[k] for k in ("head", "branch", "status", "index")
    }
    # Two commits: the standard plan, and the lock on top of it.
    assert git(place.origin, "rev-parse", f"{TAG}~2").strip() == base
    assert git(place.origin, "diff", "--name-status", f"{TAG}~2", f"{TAG}~1").splitlines() == [
        f"A\t{CYCLE_JSON}",
        f"A\t{PLAN}",
    ]
    assert git(place.origin, "diff", "--name-status", f"{TAG}~1", TAG).split() == ["A", LOCK_MD]


def test_the_record_names_the_files_of_the_tagged_commits_parent(place: Place) -> None:
    record = place.lock().record
    parent = git(place.origin, "rev-parse", f"{TAG}^").strip()
    assert record.commit == parent
    assert record.method_sha256 == sha256(show(place, parent, "METHOD.md"))
    assert record.plan_sha256 == sha256(show(place, parent, PLAN))
    assert record.cycle_json_sha256 == sha256(show(place, parent, CYCLE_JSON))
    assert record.release_json_sha256 == sha256(show(place, parent, "release.json"))
    names = git(place.origin, "ls-tree", "-r", "--name-only", parent, "src/open_evaluation")
    lines = sorted(f"{sha256(show(place, parent, name))}  {name}\n" for name in names.split())
    assert record.package_sha256 == sha256("".join(lines).encode())


def test_the_record_fixes_the_dates_the_data_and_the_engine(place: Place) -> None:
    record = place.lock(clock=FakeClock(at(FIRST_LOCK, 9, 42))).record
    assert record.locked_at == at(FIRST_LOCK, 9, 42)
    assert record.lock_date == date(2027, 3, 1)
    assert record.window_start == date(2027, 3, 2)
    assert record.twelve_month_date == date(2028, 3, 2)
    assert record.matches_sha256 == sha256((place.data / "matches.csv").read_bytes())
    assert record.data_version == record.matches_sha256[:12]
    assert record.withheld_sha256 == sha256((place.data / "withheld.csv").read_bytes())
    assert record.locked_release.installed_files_sha256.startswith("b3452fe1ae75a39e")
    assert record.locked_release.version == "1.0.0"
    assert (record.candidate, record.previous, record.late_reason) == (None, None, None)


def test_rows_after_the_lock_date_are_left_out_and_counted(place: Place) -> None:
    record = place.lock().record
    assert record.rows_after_lock_date == 1
    assert record.history.matches == 2
    assert (record.history.first, record.history.last) == (date(2027, 2, 20), FIRST_LOCK)
    history = (place.records / "locks/cycle-01/history.csv").read_bytes()
    assert record.history.sha256 == sha256(history)
    assert [line.split(",")[0] for line in history.decode().splitlines()] == [
        "match_id",
        match_id(1),
        match_id(2),
    ]


def test_the_scores_are_never_read(place: Place) -> None:
    place.write_data(match_row(1, played_on=str(FIRST_LOCK), games="unreadable"))
    assert place.lock().record.history.matches == 1


def test_the_private_record_renders_the_public_file(place: Place) -> None:
    locked = place.lock()
    record = decode(LockRecord, place.store.lock(1))
    assert record == locked.record
    assert render_lock(record).encode() == show(place, TAG, LOCK_MD)
    assert place.store.pending(1) == []
    assert (place.records / "exports" / record.data_version / "matches.csv").is_file()
    assert stat.S_IMODE((place.records / "locks/cycle-01").stat().st_mode) == 0o700


def test_every_commit_is_signed_off(place: Place) -> None:
    place.lock()
    bodies = git(place.origin, "log", "--format=%an <%ae>%n%B%x00", "main..lock/cycle-01")
    commits = [body.strip() for body in bodies.split("\0") if body.strip()]
    assert len(commits) == 2
    who = "Test Maintainer <maintainer@example.org>"
    for text in commits:
        assert text.splitlines()[0] == who
        assert text.splitlines()[-1] == f"Signed-off-by: {who}"


# The plan.


def test_a_merged_plan_is_locked_as_it_is(place: Place) -> None:
    merge_plan(place)
    main = remote_refs(place)["refs/heads/main"]
    record = place.lock().record
    assert (record.rule, record.standard_plan_reason, record.commit) == ("none", None, main)
    assert show(place, TAG, PLAN) == b"Our plan.\n"


@pytest.mark.parametrize("missing", [None, PLAN, CYCLE_JSON])
def test_without_both_plan_files_the_standard_plan_is_locked(
    missing: str | None, place: Place
) -> None:
    if missing:
        merge_plan(place)
        place.merge({missing: None})
    record = place.lock().record
    assert (record.rule, record.standard_plan_reason) == ("none", "no_plan_merged")
    plan, rule = standard_plan(1, "no_plan_merged")
    assert show(place, TAG, PLAN).decode() == plan
    assert show(place, TAG, CYCLE_JSON).decode() == rule
    assert "no plan for it was merged" in show(place, TAG, LOCK_MD).decode()


def test_a_stale_plan_is_replaced(place: Place) -> None:
    release = asdict(read_release(place.repo / "release.json")) | {"engine_version": "0.9.0"}
    merge_plan(
        place, rule="feature", reason="Why.", candidate=in_repository(place, built_on=release)
    )
    record = place.lock().record
    assert (record.rule, record.standard_plan_reason) == ("none", "stale_plan")
    assert record.candidate is None
    assert show(place, TAG, PLAN).decode() == standard_plan(1, "stale_plan")[0]


@pytest.mark.parametrize("exact", [True, False])
def test_a_candidate_in_the_package_is_locked_if_its_parity_holds(
    exact: bool, place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The parity test itself runs on the whole stand-in, which test_candidate.py checks.
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])

    def predictor(ledger: list, cfg: object, setting: object) -> list:
        return predict(ledger, cfg)[0 if exact else 1 :]

    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(predictor, {"w": 0.5}, False))
    merge_plan(place, rule="feature", reason="Why.", candidate=in_repository(place))
    record = place.lock().record
    if exact:
        assert (record.rule, record.standard_plan_reason) == ("feature", None)
        assert record.candidate.package_sha256 == record.package_sha256
    else:
        assert (record.rule, record.standard_plan_reason) == ("none", "parity_failed")
        assert record.candidate is None


def test_an_engine_candidate_is_locked_from_its_wheel(place: Place, refused: Callable) -> None:
    wheel = make_wheel(place.folder / "engine.whl")
    release = read_release(place.repo / "release.json")
    candidate = asdict(engine_candidate(wheel, built_on=release))
    merge_plan(place, rule="feature", reason="Why.", candidate=candidate)
    refused("--candidate-wheel is needed", CandidateError)
    record = place.lock(candidate_wheel=wheel).record
    assert (record.rule, record.standard_plan_reason) == ("feature", None)
    assert record.candidate.wheel_sha256 == sha256(wheel.read_bytes())
    assert record.candidate.version == "1.1.0"
    assert record.candidate.wheel_sha256 in show(place, TAG, LOCK_MD).decode()


# The refusals. Each leaves the checkout and the remote as they were.


@pytest.mark.parametrize(
    "now",
    [
        at(FIRST_LOCK, 10),
        at(FIRST_LOCK + timedelta(days=1)),
        at(FIRST_LOCK - timedelta(days=1), 23),
    ],
)
def test_a_lock_outside_the_session_is_refused(now: datetime, refused: Callable) -> None:
    refused("Monday before 10:00 UTC", SessionError, clock=FakeClock(now))


def test_a_lock_that_runs_past_ten_is_refused(refused: Callable) -> None:
    clock = FakeClock(at(FIRST_LOCK, 9, 59), on_call=3, then=at(FIRST_LOCK, 10))
    refused("Monday before 10:00 UTC", SessionError, clock=clock)


def test_a_lock_that_runs_into_another_session_is_refused(refused: Callable) -> None:
    clock = FakeClock(at(FIRST_LOCK), on_call=3, then=at(FIRST_LOCK + timedelta(weeks=1)))
    refused("another date", clock=clock)


@pytest.mark.parametrize("name", ["METHOD.md", "new.txt"])
def test_a_checkout_with_changes_is_refused(name: str, place: Place, refused: Callable) -> None:
    (place.repo / name).write_text("changed")
    refused("uncommitted changes")


def test_a_checkout_behind_main_is_refused(place: Place, refused: Callable) -> None:
    place.merge({"new.txt": "merged"}, pull=False)
    refused("latest commit of main")


def test_a_checkout_ahead_of_main_is_refused(place: Place, refused: Callable) -> None:
    git(place.repo, "commit", "-q", "--allow-empty", "-m", "Not merged")
    refused("latest commit of main")


def test_a_running_package_that_is_not_the_merged_one_is_refused(
    place: Place, refused: Callable
) -> None:
    place.merge({"src/open_evaluation/extra.py": "# more\n"})
    refused("running package")


def test_an_engine_that_is_not_the_release_is_refused(place: Place, refused: Callable) -> None:
    release = asdict(read_release(place.repo / "release.json")) | {"engine_version": "1.0.1"}
    place.merge({"release.json": json.dumps(release)})
    refused("installed engine", OpenEvalError)


@pytest.mark.parametrize("cycle", [0, 2, 3])
def test_a_cycle_that_is_not_the_next_one_is_refused(cycle: int, refused: Callable) -> None:
    refused("next cycle to lock is 1", cycle=cycle)


def test_a_locked_cycle_is_refused(place: Place, refused: Callable) -> None:
    place.lock()
    refused("already locked")
    # Neither a merge of the branch nor another records folder changes that.
    shown = {name: show(place, TAG, name).decode() for name in (PLAN, CYCLE_JSON, LOCK_MD)}
    place.merge(shown)
    refused("already locked", clock=FakeClock(at(FIRST_LOCK + timedelta(weeks=1))))


def test_a_lock_branch_without_its_tag_is_refused(place: Place, refused: Callable) -> None:
    git(place.repo, "push", "-q", "origin", f"HEAD:{BRANCH}")
    refused("branch lock/cycle-01")


def test_a_tag_in_the_checkout_only_is_refused(place: Place, refused: Callable) -> None:
    git(place.repo, "update-ref", TAG, "HEAD")
    refused("tag cycle-01-lock")


def test_a_merged_lock_file_is_refused(place: Place, refused: Callable) -> None:
    place.merge({LOCK_MD: "A lock.\n"})
    refused("lock.md")


def test_a_lock_in_the_records_only_is_refused(place: Place, refused: Callable) -> None:
    place.store.write_pending(1, "a" * 40, b"{}", b"")
    place.store.finish(1, "a" * 40)
    refused("already has a lock record")


@pytest.mark.parametrize("text", [None, "# no hashes yet\n"])
def test_no_hash_list_is_refused(text: str | None, place: Place, refused: Callable) -> None:
    place.merge({"checks/forbidden-terms.sha256": text})
    refused("hash list", MissingHashListError)


@pytest.mark.parametrize("space", [" ", "\n", "\n\n   "])
def test_an_unconfirmed_rule_in_section_9_is_refused(
    space: str, place: Place, refused: Callable
) -> None:
    method = (place.repo / "METHOD.md").read_text()
    start = method.index("## 9. ")
    flag = FLAG.replace("the owner", f"the{space}owner")
    changed = method[:start] + method[start:].replace("confirmed", flag, 1)
    place.merge({"METHOD.md": changed})
    refused("section 9")


def test_the_same_words_in_another_section_do_not_stop_a_lock(place: Place) -> None:
    method = (place.repo / "METHOD.md").read_text()
    place.merge({"METHOD.md": method.replace("## 9. ", f"{FLAG}\n\n## 9. ") + f"\n{FLAG}\n"})
    place.lock()


def test_a_method_without_section_9_is_refused(place: Place, refused: Callable) -> None:
    method = (place.repo / "METHOD.md").read_text()
    place.merge({"METHOD.md": method.replace("## 9. ", "## Nine ")})
    refused("section 9")


def test_no_history_is_refused(place: Place, refused: Callable) -> None:
    place.write_data(match_row(1, played_on="2027-03-02"))
    refused("no match dated on or before")


def test_no_withheld_file_is_refused(place: Place, refused: Callable) -> None:
    (place.data / "withheld.csv").unlink()
    refused("withheld.csv")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"cycle": 2}, "cycle must be 1"),
        ({"rule": "defaults"}, "rule must be one of"),
        (json.loads(standard_plan(1, "no_plan_merged")[1]), "standard"),
    ],
)
def test_a_merged_plan_that_is_not_valid_is_refused(
    changes: dict[str, object], reason: str, place: Place, refused: Callable
) -> None:
    text = json.dumps(changes) if len(changes) == 6 else cycle_json(place, **changes)
    place.merge({PLAN: "Our plan.\n", CYCLE_JSON: text})
    refused(reason)


def test_a_package_that_changed_after_its_plan_is_refused(
    place: Place, refused: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = InRepository(lambda ledger, cfg, setting: [], {"w": 0.5}, False)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    candidate = in_repository(place, package_sha256="0" * 64)
    merge_plan(place, rule="feature", reason="Why.", candidate=candidate)
    refused("the plan names package version", CandidateError)


def test_a_wheel_without_an_engine_candidate_is_refused(place: Place, refused: Callable) -> None:
    refused("--candidate-wheel", candidate_wheel=place.folder / "engine.whl")
    merge_plan(place)
    refused("--candidate-wheel", candidate_wheel=place.folder / "engine.whl")


def test_a_code_of_the_input_in_a_public_text_is_refused(
    place: Place, refused: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = lock.render_lock
    for code in (player(1), match_id(2), match_id(9001)):
        monkeypatch.setattr(lock, "render_lock", lambda record, code=code: real(record) + code)
        refused("lock.md", IdentifierError)


def test_a_forbidden_term_in_a_public_text_is_refused(
    place: Place, refused: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lock, "render_lock", lambda record: f"A {TERM}.\n")
    refused("lock.md", ForbiddenTermError)
    monkeypatch.setattr(lock, "standard_plan", lambda *args: (f"A {TERM}.\n", "{}\n"))
    refused("plan.md", ForbiddenTermError)


# A second cycle.


@pytest.fixture
def second(place: Place) -> Place:
    """Cycle 1 is locked, and its window has ended with today's count."""
    place.lock()
    place.write_run(SECOND_LOCK, Stop(date(2027, 3, 12), True, SECOND_LOCK, "a" * 12))
    return place


SECOND_CLOCK = FakeClock(at(SECOND_LOCK))


def test_the_next_cycle_locks_in_the_session_that_set_the_stop(second: Place) -> None:
    record = second.lock(2, SECOND_CLOCK).record
    assert record.cycle == 2
    assert record.previous == Stop(date(2027, 3, 12), True, SECOND_LOCK, "a" * 12)
    assert record.history.matches == 3
    assert second.store.locked_cycles() == [1, 2]


def test_no_count_on_the_day_is_refused(place: Place, refused: Callable) -> None:
    place.lock()
    refused("count first", cycle=2, clock=SECOND_CLOCK)
    week_before = SECOND_LOCK - timedelta(weeks=1)
    place.write_run(week_before, Stop(date(2027, 3, 5), True, week_before, "a" * 12))
    refused("count first", cycle=2, clock=SECOND_CLOCK, late_reason="Ill.")


def test_a_window_that_is_still_open_is_refused(place: Place, refused: Callable) -> None:
    place.lock()
    place.write_run(SECOND_LOCK, None)
    refused("no stopping date", cycle=2, clock=SECOND_CLOCK)


def test_other_data_than_the_count_read_are_refused(second: Place, refused: Callable) -> None:
    second.write_data(match_row(1, played_on="2027-02-20"))
    refused("same export", cycle=2, clock=SECOND_CLOCK)


def test_records_without_the_previous_lock_are_refused(second: Place, refused: Callable) -> None:
    (second.records / "locks").rename(second.records / "moved")
    refused("no lock record of cycle 1", OpenEvalError, cycle=2, clock=SECOND_CLOCK)


def test_a_late_lock_needs_a_reason_and_keeps_it_private(place: Place, refused: Callable) -> None:
    place.lock()
    set_on = SECOND_LOCK - timedelta(weeks=1)
    place.write_run(SECOND_LOCK, Stop(date(2027, 3, 5), True, set_on, "a" * 12))
    for reason in (None, " "):
        refused("--late-reason", cycle=2, clock=SECOND_CLOCK, late_reason=reason)
    record = place.lock(2, SECOND_CLOCK, late_reason="The maintainer was ill.").record
    assert record.late_reason == "The maintainer was ill."
    public = show(place, "refs/tags/cycle-02-lock", "cycles/02/lock.md").decode()
    assert "later session" in public
    assert "maintainer was ill" not in public


def test_the_help_says_that_the_reason_for_a_late_lock_becomes_public() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers()
    lock.register(commands)
    [option] = [one for one in commands.choices["lock"]._actions if one.dest == "late_reason"]
    assert "the cycle's report shows it" in option.help
    assert "private" not in option.help


def test_a_late_reason_for_a_lock_in_time_is_refused(second: Place, refused: Callable) -> None:
    refused("not late", cycle=2, clock=SECOND_CLOCK, late_reason="Ill.")


def test_the_first_lock_is_never_late(refused: Callable) -> None:
    refused("not late", late_reason="Ill.")


# Main moves.


def test_a_merge_while_the_lock_runs_is_refused(place: Place) -> None:
    clock = FakeClock(
        at(FIRST_LOCK), on_call=2, action=lambda: place.merge({"new.txt": "x"}, pull=False)
    )
    with pytest.raises(LockError, match="main moved"):
        place.lock(clock=clock)
    assert remote_refs(place).keys() == {"refs/heads/main"}
    assert place.store.pending(1) == []


def test_a_plan_merged_after_the_lock_conflicts_with_it(place: Place) -> None:
    place.lock()
    place.merge({PLAN: "Our plan.\n", CYCLE_JSON: cycle_json(place)})
    git(place.repo, "fetch", "-q", "origin")
    with pytest.raises(subprocess.CalledProcessError) as error:
        git(place.repo, "merge", "origin/lock/cycle-01")
    assert f"Merge conflict in {PLAN}" in error.value.stdout


# Interruptions.


class Stopped(BaseException):
    """Stands for a killed process: nothing in the package catches it."""


def stop(*args: object) -> None:
    raise Stopped


def test_a_stop_before_the_push_leaves_nothing_public(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(lock, "_push", stop)
        place.lock()
    assert remote_refs(place).keys() == {"refs/heads/main"}
    [left] = place.store.pending(1)
    # The next session locks anew, and removes what was left.
    later = FIRST_LOCK + timedelta(weeks=1)
    locked = place.lock(clock=FakeClock(at(later)))
    assert (locked.commit != left, locked.record.lock_date) == (True, later)
    assert place.store.pending(1) == []


@pytest.mark.parametrize("day", [0, 1])
def test_a_stop_after_the_push_is_finished_by_a_second_run(
    day: int, place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(Records, "finish", stop)
        place.lock()
    refs = remote_refs(place)
    assert refs[TAG] == refs[BRANCH]
    assert place.store.locked_cycles() == []
    # Neither the hour nor the state of the checkout matters now.
    (place.repo / "new.txt").write_text("x")
    git(place.repo, "tag", "-d", "cycle-01-lock")
    finished = place.lock(clock=FakeClock(at(FIRST_LOCK + timedelta(days=day), 15)))
    assert finished.commit == refs[TAG]
    assert remote_refs(place) == refs
    assert decode(LockRecord, place.store.lock(1)) == finished.record
    assert finished.record.lock_date == FIRST_LOCK
    assert git(place.repo, "rev-parse", TAG).strip() == refs[TAG]


def test_a_lock_that_cannot_be_recorded_says_that_it_is_public(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object) -> None:
        raise OSError("the disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(Records, "finish", full)
        with pytest.raises(LockError, match="locked on origin.*disk is full.*Run lock again"):
            place.lock()
    assert place.lock().commit == remote_refs(place)[TAG]


def fail_after(place: Place, monkeypatch: pytest.MonkeyPatch, *, push: bool, ask: bool) -> None:
    """Make git push report a failure, after it worked when push is set.

    With ask unset, the remote cannot be asked from then on.
    """
    real = lock.git
    failed = False

    def fake(folder: Path, *args: str, **options: object) -> bytes:
        nonlocal failed
        if args[0] == "push":
            failed = True
            if push:
                real(folder, *args, **options)
            raise GitError("the connection was lost")
        if failed and not ask and args[0] == "ls-remote":
            raise GitError("no network")
        return real(folder, *args, **options)

    monkeypatch.setattr(lock, "git", fake)


def test_a_push_that_worked_but_reported_a_failure_is_a_lock(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_after(place, monkeypatch, push=True, ask=True)
    assert place.lock().commit == remote_refs(place)[TAG]
    assert place.store.locked_cycles() == [1]


def test_a_push_that_failed_leaves_nothing_public(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = place.state()
    fail_after(place, monkeypatch, push=False, ask=True)
    with pytest.raises(LockError, match="origin does not show the lock"):
        place.lock()
    # Only the private record is left, in case the remote completes the push later.
    [left] = place.store.pending(1)
    assert place.state() == before | {"locks": f"cycle-01.pending-{left}"}


@pytest.mark.parametrize("pushed", [True, False])
def test_a_push_with_an_unknown_result_is_settled_by_a_second_run(
    pushed: bool, place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        fail_after(place, patch, push=pushed, ask=False)
        with pytest.raises(LockError, match="Run lock again"):
            place.lock()
    [left] = place.store.pending(1)
    locked = place.lock()
    if pushed:
        assert locked.commit == left
    assert remote_refs(place)[TAG] == locked.commit
    assert place.store.pending(1) == []
    assert place.store.locked_cycles() == [1]


def test_a_remote_that_refuses_the_tag_gets_no_branch_either(place: Place) -> None:
    hook = place.origin / "hooks/update"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text('#!/bin/sh\ncase "$1" in refs/tags/*) exit 1;; esac\n')
    hook.chmod(0o755)
    with pytest.raises(LockError, match="origin does not show the lock"):
        place.lock()
    assert remote_refs(place).keys() == {"refs/heads/main"}


# Guards on the guards.


def test_no_other_protocol_than_a_local_folder_works(place: Place, refused: Callable) -> None:
    git(place.repo, "remote", "set-url", "origin", "https://example.org/repository.git")
    with pytest.raises(GitError, match="'https' not allowed"):
        place.lock()


@pytest.mark.parametrize(
    ("command", "options"),
    [
        ("count", {"--data", "--records"}),
        (
            "lock",
            {"--repo", "--data", "--records", "--cycle", "--candidate-wheel", "--late-reason"},
        ),
    ],
)
def test_no_option_changes_the_clock_or_skips_a_guard(command: str, options: set[str]) -> None:
    module = __import__(f"open_evaluation.{command}", fromlist=[command])
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers()
    module.register(commands)
    actions = commands.choices[command]._actions
    assert {name for action in actions for name in action.option_strings} == options | {
        "-h",
        "--help",
    }


@pytest.mark.parametrize("name", ["clock", "count", "lock", "records", "window"])
def test_no_environment_variable_is_read(name: str) -> None:
    text = (Path(lock.__file__).parent / f"{name}.py").read_text()
    assert "environ" not in text
    assert "getenv" not in text


def test_the_command_passes_its_options_and_says_what_comes_next(
    place: Place, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = lock.run_lock
    clock = FakeClock(at(FIRST_LOCK))
    monkeypatch.setattr(
        lock, "run_lock", lambda *args, **options: real(*args, **options, clock=clock)
    )
    folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
    assert main(["lock", *map(str, folders), "--cycle", "1"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "Cycle 1 is locked."
    assert f"tag: cycle-01-lock at {remote_refs(place)[TAG]}" in out
    assert "rows dated after the lock date, left out: 1" in out
    assert "gh pr create --base main --head lock/cycle-01 --title" in out[-1]


def test_the_command_refuses_with_a_message(
    place: Place, capsys: pytest.CaptureFixture[str]
) -> None:
    (place.data / "matches.csv").write_bytes(csv_bytes(match_row(1)))
    folders = ["--repo", place.repo, "--data", place.data, "--records", place.data]
    assert main(["lock", *map(str, folders), "--cycle", "1"]) == 2
    assert "separate folders" in capsys.readouterr().err
