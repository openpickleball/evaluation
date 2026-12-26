# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval relock: what a correction of a lock record makes, and what it refuses."""

import argparse
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import git, match_id, player
from lock_repo import TERM, FakeClock, Place
from open_evaluation import OpenEvalError, relock
from open_evaluation.cli import main
from open_evaluation.commits import CheckoutError, CommitBuilder
from open_evaluation.deviations import RunKind
from open_evaluation.lock_correction import (
    CHANGEABLE,
    CorrectionError,
    LockCorrection,
    lock_in_force,
    read_corrections,
    read_lock,
    render_correction,
)
from open_evaluation.paths import PrivatePathError
from open_evaluation.publish import IdentifierError
from open_evaluation.release import EngineMismatchError
from open_evaluation.relock import RelockError, run_relock
from open_evaluation.run_record import RunRecord
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, term_hash
from open_evaluation.typed_json import encode
from relock_repo import (
    BRANCH_1,
    BRANCH_2,
    FILE_1,
    FILE_2,
    REASON,
    TAG_1,
    TAG_2,
    THURSDAY,
    build_wrong,
    correct,
    correct_wrongly,
    everything,
    release_template,
    release_wheel,
    wrong_template,
)
from score_repo import LOCK_TAG, MAIN, SCORE_TAG, ScorePlace, copy_scoring
from test_candidate import make_wheel
from test_release import RELEASE

__all__ = ["release_template", "wrong_template"]  # fixtures

type Refused = Callable[..., pytest.ExceptionInfo[OpenEvalError]]


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    """The first cycle's record has a wrong engine digest and a wrong hash of METHOD.md."""
    return copy_scoring(wrong_template, tmp_path)


@pytest.fixture
def refused(wrong: ScorePlace) -> Refused:
    """Relock, and check that it is refused with this reason and that nothing changed."""

    def check(
        why: str, error: type[OpenEvalError] = RelockError, cycle: int = 1, **options: object
    ) -> pytest.ExceptionInfo[OpenEvalError]:
        before = everything(wrong)
        with pytest.raises(error, match=why) as found:
            correct(wrong, cycle, **options)
        assert everything(wrong) == before
        return found

    return check


def unchecked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let a locked run start on a wrong record, as code without the check would."""
    monkeypatch.setattr("open_evaluation.score._check_locked_run", lambda *args: None)


# What a correction makes.


def test_a_correction_reaches_the_remote_as_a_branch_and_a_tag(wrong: ScorePlace) -> None:
    before, refs = everything(wrong), wrong.remote()
    done = correct(wrong)
    after = wrong.remote()
    assert after == refs | {BRANCH_1: done.commit, TAG_1: done.commit}
    # One commit on that of the lock, which adds one file.
    assert git(wrong.origin, "rev-parse", f"{done.commit}^@").split() == [refs[LOCK_TAG]]
    changed = git(wrong.origin, "diff", "--name-status", refs[LOCK_TAG], done.commit)
    assert changed.split() == ["A", FILE_1]
    message = git(wrong.origin, "log", "-1", "--format=%B", done.commit)
    assert message.startswith("Correct the lock record of cycle 1\n")
    assert "Signed-off-by: Test Maintainer <maintainer@example.org>" in message
    # The checkout is as it was, but for the tag and where git noted origin's branch.
    state = everything(wrong)
    assert {k: state[k] for k in ("HEAD", "status", "index", "records")} == {
        k: before[k] for k in ("HEAD", "status", "index", "records")
    }
    added = {
        line.split("\t")[1]
        for line in set(state["refs"].splitlines()) - set(before["refs"].splitlines())
    }
    assert added == {TAG_1, BRANCH_1.replace("heads", "remotes/origin")}
    # One private record more, and none that is unfinished.
    new = state["all records"].keys() - before["all records"].keys()
    assert new == {wrong.records / "corrections/cycle-01/r1.json"}


def test_the_corrected_record_has_the_values_of_the_lock_itself(wrong: ScorePlace) -> None:
    """The second lock was taken from the same files by the same engine, and was right."""
    original, second = read_lock(wrong.store, 1), read_lock(wrong.store, 2)
    done = correct(wrong)
    lock = replace(
        original, method_sha256=second.method_sha256, locked_release=second.locked_release
    )
    assert done.correction == LockCorrection(
        cycle=1,
        number=1,
        corrects=wrong.remote()[LOCK_TAG],
        corrected_at=THURSDAY.replace(microsecond=0),
        reason=REASON,
        first_score="not_started",
        lock=lock,
    )
    assert done.changed == ("method_sha256", "locked_release.installed_files_sha256")
    assert not done.finished
    assert read_corrections(wrong.store, 1) == (done.correction,)
    assert read_lock(wrong.store, 1) == original
    public = git(wrong.origin, "show", f"{TAG_1}:{FILE_1}")
    assert public == render_correction(done.correction, original)


def test_a_second_correction_stands_on_the_first(wrong: ScorePlace) -> None:
    first = correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    done = correct(wrong)
    assert done.correction.number == 2
    assert done.correction.corrects == first.commit
    assert done.changed == ("method_sha256",)
    refs = wrong.remote()
    assert (refs[TAG_1], refs[TAG_2], refs[BRANCH_2]) == (first.commit, done.commit, done.commit)
    assert git(wrong.origin, "rev-parse", f"{done.commit}^@").split() == [first.commit]
    changed = git(wrong.origin, "diff", "--name-status", first.commit, done.commit)
    assert changed.split() == ["A", FILE_2]


def test_the_values_are_those_of_the_tags_files_and_no_others(wrong: ScorePlace) -> None:
    base = relock.read_base(wrong.repo, relock.CycleNames(1), None)
    values = relock.true_values(base, "a" * 40, relock.CycleNames(1))
    assert values.keys() == CHANGEABLE


@pytest.mark.parametrize("days", range(7))
@pytest.mark.parametrize("hour", [0, 9, 10, 23])
def test_no_day_and_no_time_is_refused(days: int, hour: int) -> None:
    now = datetime(2027, 3, 15, hour, 30, tzinfo=UTC) + timedelta(days=days)
    assert relock.time_of(now) == now


def test_a_correction_can_be_made_late_on_a_sunday(wrong: ScorePlace) -> None:
    zone = datetime.fromisoformat("2027-03-21T20:30:00-05:00")
    done = correct(wrong, clock=FakeClock(zone))
    assert done.correction.corrected_at.isoformat() == "2027-03-22T01:30:00+00:00"


def test_no_tag_of_the_checkout_follows_the_push(wrong: ScorePlace) -> None:
    git(wrong.repo, "config", "push.followTags", "true")
    git(wrong.repo, "tag", "-a", "-m", "A private note", "mine", LOCK_TAG)
    correct(wrong)
    assert "refs/tags/mine" not in wrong.remote()


# Whether the first locked score run came before.


@pytest.mark.parametrize(
    ("kind", "first_score"),
    [
        ("submitters", "not_started"),
        ("refused", "not_started"),
        ("deviation", "not_started"),
        ("locked", "started"),
    ],
)
def test_only_a_locked_run_counts_as_started(
    kind: RunKind, first_score: str, wrong: ScorePlace
) -> None:
    run = RunRecord(
        kind=kind,
        started_at=THURSDAY,
        reason="Why." if kind == "deviation" else None,
        deviation_number=1 if kind == "deviation" else None,
        commit="a" * 40,
        package_version="0.1.0",
        package_sha256="b" * 64,
        data_version="c" * 12,
        matches_sha256="c" * 64,
        counts_sha256="e" * 64,
        submitter_check=None,
        resamples=None,
    )
    wrong.store.add_run(1, encode(run))
    assert correct(wrong).correction.first_score == first_score


def test_a_published_deviation_is_no_locked_result(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The public text must stay true beside it, and it is a published result too."""
    with monkeypatch.context() as patch:
        unchecked(patch)
        wrong.fail_locked()
    scored = wrong.score(deviation="The code had a fault.")
    git(wrong.repo, "push", "-q", "origin", scored.branch)
    text = wrong.report(scored.commit, folder="cycles/01/deviation-1")
    wrong.merge({"cycles/01/deviation-1/report.md": text}, pull=False)
    assert correct(wrong).correction.first_score == "started"
    public = git(wrong.origin, "show", f"{TAG_1}:{FILE_1}")
    assert "before the result of a locked run was public" in public
    assert "any result" not in public


def test_a_look_at_the_submitters_is_no_locked_run(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        unchecked(patch)
        wrong.look()
    assert [run.kind for run in wrong.runs().values()] == ["submitters"]
    assert correct(wrong).correction.first_score == "not_started"


def test_a_locked_run_that_failed_came_before(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        unchecked(patch)
        wrong.fail_locked()
    assert SCORE_TAG not in wrong.remote()
    assert correct(wrong).correction.first_score == "started"
    assert "before the result of a locked run was public" in git(
        wrong.origin, "show", f"{TAG_1}:{FILE_1}"
    )


def test_a_public_result_of_another_machine_came_before(wrong: ScorePlace) -> None:
    git(wrong.origin, "update-ref", SCORE_TAG, MAIN)
    assert wrong.runs() == {}
    assert correct(wrong).correction.first_score == "public"


def test_a_public_result_of_a_logged_run_came_before(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        unchecked(patch)
        wrong.fail_locked()
    git(wrong.origin, "update-ref", SCORE_TAG, MAIN)
    assert correct(wrong).correction.first_score == "public"


# What is refused.


def test_a_right_lock_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    wrong.to_tag(2)
    refused("nothing differs", cycle=2)


def test_a_lock_that_was_corrected_already_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    correct(wrong)
    refused("nothing differs")


def test_a_cycle_that_is_not_locked_is_refused(refused: Refused) -> None:
    refused("cycle 3 is not locked on origin", cycle=3)


def test_a_private_record_that_is_not_the_public_one_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    path = wrong.records / "locks/cycle-01/lock.json"
    path.write_bytes(encode(replace(read_lock(wrong.store, 1), rows_after_lock_date=99)))
    refused("does not match cycles/01/lock.md", ScoreError)


def test_a_private_correction_that_is_not_the_public_one_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    done = correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    path = wrong.records / "corrections/cycle-01/r1.json"
    path.write_bytes(encode(replace(done.correction, reason="Another one.")))
    refused("cycle-01-lock-r1, which this version cannot read", ScoreError)
    path.unlink()
    refused("cycle-01-lock-r1, which this version cannot read", ScoreError)


@pytest.mark.parametrize("name", ["METHOD.md", "new.txt"])
def test_a_checkout_with_changes_is_refused(name: str, wrong: ScorePlace, refused: Refused) -> None:
    (wrong.repo / name).write_text("changed")
    refused("uncommitted changes", CheckoutError)


def test_a_remote_with_two_addresses_is_refused(wrong: ScorePlace) -> None:
    other = str(wrong.folder / "elsewhere.git")
    git(wrong.repo, "remote", "set-url", "--push", "origin", other)
    with pytest.raises(CheckoutError, match="one address"):
        run_relock(wrong.repo, wrong.records, 1, reason=REASON, release_wheel=release_wheel(wrong))
    assert TAG_1 not in wrong.remote()


@pytest.mark.parametrize("where", ["main", "cycle-02-lock", f"{LOCK_TAG}~1"])
def test_a_checkout_of_another_commit_is_refused(
    where: str, wrong: ScorePlace, refused: Refused
) -> None:
    git(wrong.repo, "switch", "-q", "--detach", where)
    refused("cycle-01-lock.*is at")


def test_a_lock_whose_commit_changed_something_else_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    """The commit before the lock then does not hold all that the lock's own commit has."""
    (wrong.repo / "METHOD.md").write_text("Another method.\n")
    git(wrong.repo, "commit", "-qa", "--amend", "--no-edit")
    git(wrong.repo, "push", "-q", "-f", "origin", f"HEAD:{LOCK_TAG}")
    refused("cycle-01-lock does more than to add cycles/01/lock.md")


def test_records_in_a_checkout_are_refused(wrong: ScorePlace) -> None:
    with pytest.raises(PrivatePathError):
        run_relock(
            wrong.repo, wrong.repo / "records", 1, reason=REASON, release_wheel=Path("release.whl")
        )


def test_a_clock_without_a_zone_is_refused(refused: Refused) -> None:
    refused("time zone", clock=FakeClock(THURSDAY.replace(tzinfo=None)))


@pytest.mark.parametrize("where", ["origin", "repo"])
def test_a_leftover_name_of_the_next_correction_is_refused(
    where: str, wrong: ScorePlace, refused: Refused
) -> None:
    ref = BRANCH_1 if where == "origin" else TAG_1
    git(getattr(wrong, where), "update-ref", ref, LOCK_TAG)
    refused(ref.split("/", 2)[2])


def test_a_file_of_the_next_correction_on_main_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    wrong.merge({FILE_1: "By hand.\n"}, pull=False)
    refused(f"main already has {FILE_1}")


# The wheel of the release and the installed engine.


def test_another_wheel_of_the_same_files_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    other = make_wheel(
        wrong.folder / "other.whl", version=RELEASE.engine_version, requires=["x; extra == 'y'"]
    )
    refused("other.whl has the sha256 .* release.json", release_wheel=other)


def test_a_wheel_that_is_not_there_is_refused(wrong: ScorePlace) -> None:
    before = everything(wrong)
    with pytest.raises(FileNotFoundError):
        correct(wrong, release_wheel=wrong.folder / "gone.whl")
    assert everything(wrong) == before


def test_an_installed_engine_that_differs_from_the_wheel_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.release._checked_files", lambda: "0" * 64)
    refused("installed engine.*not those of")


def test_an_installed_engine_of_another_version_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.release.metadata.version", lambda name: "1.0.1")
    refused("installed engine is version 1.0.1", EngineMismatchError)


def test_a_wheel_whose_published_set_is_another_one_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The set is read from the wheel by a process of its own, not from the installed engine."""
    script = "print('0' * 16)"
    monkeypatch.setattr("open_evaluation.candidate._FINGERPRINT_SCRIPT", script)
    refused("release.whl.*fingerprint 0000000000000000")


def test_a_candidate_wheel_is_refused_without_an_engine_candidate(
    wrong: ScorePlace, refused: Refused
) -> None:
    refused("takes no --candidate-wheel", ScoreError, candidate_wheel=release_wheel(wrong))


# The reason.


@pytest.mark.parametrize("reason", ["", "   ", "Two\nlines.", "A caf\u00e9.", "Tab\there."])
def test_a_reason_of_another_form_is_refused(reason: str, refused: Refused) -> None:
    refused("one line of printable ASCII", CorrectionError, reason=reason)


@pytest.mark.parametrize("code", [player(1), match_id(90), "C-TEST-0009"])
def test_a_code_in_the_reason_is_refused(code: str, refused: Refused) -> None:
    found = refused("--reason.*1 code", IdentifierError, reason=f"The match {code.lower()}.")
    assert code not in str(found.value)


def test_text_in_the_form_of_a_code_is_refused(refused: Refused) -> None:
    refused("form of a code", IdentifierError, reason="The match M-2027-ABCD-1234 was wrong.")


def test_a_forbidden_term_of_the_locks_list_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    # Main has another list by now.
    wrong.merge({str(HASH_LIST): f"{term_hash('purple giraffe')}\n"}, pull=False)
    refused("--reason", ForbiddenTermError, reason=f"A {TERM}.")


def test_a_forbidden_term_of_mains_list_only_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    """The pull request is checked with that list, so the file could never merge."""
    wrong.merge({str(HASH_LIST): f"{term_hash('purple giraffe')}\n"}, pull=False)
    refused("--reason", ForbiddenTermError, reason="A Purple  Giraffe.")


# What arrives before the push.


def test_a_ref_that_arrives_before_the_push_stops_it(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = everything(wrong)
    real = CommitBuilder.commit

    def late(*args: object) -> str:
        commit = real(*args)
        wrong.merge({"new.txt": "x"}, pull=False)
        return commit

    with monkeypatch.context() as patch, pytest.raises(RelockError, match="Run relock again"):
        patch.setattr(CommitBuilder, "commit", late)
        correct(wrong)
    assert everything(wrong)["all records"] == before["all records"]
    assert TAG_1 not in wrong.remote()
    correct(wrong)


def test_a_logged_run_that_arrives_before_the_push_stops_it(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The public file says whether the first locked run came before the correction."""
    real = CommitBuilder.commit

    def late(*args: object) -> str:
        commit = real(*args)
        with monkeypatch.context() as patch:
            unchecked(patch)
            wrong.fail_locked()
        return commit

    with monkeypatch.context() as patch, pytest.raises(RelockError, match="Run relock again"):
        patch.setattr(CommitBuilder, "commit", late)
        correct(wrong)
    assert TAG_1 not in wrong.remote()
    assert wrong.store.pending_corrections(1) == []
    assert correct(wrong).correction.first_score == "started"


# Guards on the guards, and the command.


def test_no_option_gives_a_value_or_changes_the_clock() -> None:
    commands = argparse.ArgumentParser().add_subparsers()
    relock.register(commands)
    actions = commands.choices["relock"]._actions
    assert {name for action in actions for name in action.option_strings} == {
        "-h",
        "--help",
        "--repo",
        "--records",
        "--cycle",
        "--reason",
        "--release-wheel",
        "--candidate-wheel",
    }
    assert {one.dest for one in actions if one.required} == {
        "repo",
        "records",
        "cycle",
        "reason",
        "release_wheel",
    }


@pytest.mark.parametrize("name", ["relock", "lock_correction", "score_sources"])
def test_no_environment_variable_is_read(name: str) -> None:
    text = (Path(relock.__file__).parent / f"{name}.py").read_text()
    assert "environ" not in text
    assert "getenv" not in text


def command(place: ScorePlace, reason: str = REASON) -> list[str]:
    options = {
        "--repo": place.repo,
        "--records": place.records,
        "--cycle": 1,
        "--reason": reason,
        "--release-wheel": release_wheel(place),
    }
    return ["relock", *(str(part) for option in options.items() for part in option)]


def test_the_command_says_what_was_corrected_and_what_comes_next(
    wrong: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(command(wrong)) == 0
    out = capsys.readouterr().out.splitlines()
    commit = wrong.remote()[TAG_1]
    assert out[0] == "The lock record of cycle 1 is corrected."
    assert "corrected: method_sha256, locked_release.installed_files_sha256" in out
    assert f"tag: cycle-01-lock-r1 at {commit}" in out
    assert any(FILE_1 in line and "pull request" in line for line in out)
    assert any("lock/cycle-01 " in line and "first" in line for line in out)
    assert out[-1].endswith(
        "gh pr create --base main --head lock/cycle-01-r1 "
        '--title "Correct the lock record of cycle 1" --body "Refs #9"'
    )
    # The time is the real one.
    [correction] = read_corrections(wrong.store, 1)
    assert abs(datetime.now(UTC) - correction.corrected_at) < timedelta(minutes=5)


def test_the_command_says_that_a_second_correction_merges_after_the_first(
    wrong: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    capsys.readouterr()
    assert main(command(wrong)) == 0
    out = capsys.readouterr().out.splitlines()
    assert (
        "The branch lock/cycle-01-r2 stands on lock/cycle-01-r1. Merge the pull request of "
        "lock/cycle-01-r1 first." in out
    )
    assert f"Then the pull request of lock/cycle-01-r2 adds the one file {FILE_2}." in out
    assert "--head lock/cycle-01-r2 " in out[-1]


def test_the_command_says_that_it_finished_an_earlier_run(
    wrong: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    done = correct(wrong)
    folder = wrong.records / "corrections/cycle-01"
    (folder / "r1.json").rename(folder / f"r1.pending-{done.commit}.json")
    assert main(command(wrong, reason="Another reason.")) == 0
    out = capsys.readouterr().out
    assert "An earlier run had pushed this correction, with its own reason." in out
    assert f"tag: cycle-01-lock-r1 at {done.commit}" in out


def test_the_command_refuses_with_a_message(
    wrong: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(command(wrong, reason=" ")) == 2
    assert "ASCII" in capsys.readouterr().err
    assert main(command(wrong, reason=f"By {player(1)}.")) == 1
    assert player(1) not in capsys.readouterr().err


def test_no_other_protocol_than_a_local_folder_works(wrong: ScorePlace) -> None:
    git(wrong.repo, "remote", "set-url", "origin", "https://example.org/repository.git")
    with pytest.raises(OpenEvalError, match="'https' not allowed"):
        run_relock(wrong.repo, wrong.records, 1, reason=REASON, release_wheel=release_wheel(wrong))


# A lock with a standard plan, and one with a plan of its own.


def test_the_rule_and_the_plan_come_from_the_tag(release_template: Place, tmp_path: Path) -> None:
    plan = {
        "cycle": 1,
        "rule": "none",
        "candidate": None,
        "fitted_value": None,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": None,
    }

    def change(record: object) -> object:
        return replace(record, rule="parameter-set", standard_plan_reason="parity_failed")

    place = build_wrong(release_template, tmp_path, {1: change}, plan=plan)
    done = correct(place)
    assert done.changed == ("rule", "standard_plan_reason")
    lock = lock_in_force(place.store, 1)
    assert (lock.rule, lock.standard_plan_reason) == ("none", None)
    assert lock.lock_date == date(2027, 3, 1)
