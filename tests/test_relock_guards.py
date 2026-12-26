# SPDX-License-Identifier: AGPL-3.0-or-later
"""relock makes every check of lock, but for the three that METHOD.md section 14 lifts.

Those are the Monday session, the latest main as the base, and a cycle that is not locked
yet. The checks whose test is not here have it in test_relock.py.
"""

import hashlib
import inspect
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from conftest import git, match_id, player
from lock_repo import FLAG, TERM, Place
from open_evaluation import OpenEvalError, relock
from open_evaluation.candidate import IN_REPOSITORY, CandidateError, InRepository
from open_evaluation.cli import main
from open_evaluation.clock import utc_now
from open_evaluation.commits import CheckoutError, CommitBuilder
from open_evaluation.lock_correction import LockCorrection, render_correction
from open_evaluation.lock_record import LockRecord
from open_evaluation.publish import IdentifierError
from open_evaluation.release import EngineMismatchError, read_release
from open_evaluation.relock import RelockError, run_relock
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, MissingHashListError
from relock_repo import BRANCH_1, TAG_1, correct, everything, release_template, wrong_template
from score_repo import LOCK_TAG, MAIN, ScorePlace
from test_candidate import LATER_VERSION, engine_candidate, make_wheel
from test_lock import CYCLE_JSON, LOCK_MD, PLAN, cycle_json, in_repository
from test_release import RELEASE
from test_relock import Refused, refused, wrong

__all__ = ["refused", "release_template", "wrong", "wrong_template"]  # fixtures

SKIPPED = "refs/tags/cycle-03-lock"


def relocked_on(place: ScorePlace, files: dict[str, str | None]) -> None:
    """Move the lock of cycle 1 onto a commit with these files, and stand at its tag.

    None deletes a file. No lock could have made most of these. A tag that was pushed by
    hand can.
    """
    text = git(place.repo, "show", f"{LOCK_TAG}:{LOCK_MD}")
    git(place.repo, "switch", "-q", "--detach", f"{LOCK_TAG}~1")
    for changes, message in ((files, "Another base"), ({LOCK_MD: text}, "Lock cycle 1")):
        for name, content in changes.items():
            path = place.repo / name
            if content is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
        git(place.repo, "add", "-A")
        git(place.repo, "commit", "-q", "--allow-empty", "-m", message)
    git(place.repo, "tag", "-f", "cycle-01-lock")
    git(place.repo, "push", "-q", "-f", "origin", LOCK_TAG)


def text_of(place: Place, name: str) -> str:
    return (place.repo / name).read_text()


def test_a_lock_on_another_base_can_be_corrected(wrong: ScorePlace) -> None:
    """So each refusal below is for the file that its case changes."""
    relocked_on(wrong, {"new.txt": "x"})
    assert correct(wrong).correction.lock.commit == git(wrong.repo, "rev-parse", "HEAD~1").strip()


# The command.


@pytest.mark.parametrize(("more", "wheel"), [([], None), (["--candidate-wheel", "e"], Path("e"))])
def test_the_command_passes_only_what_its_options_hold(
    more: list[str], wheel: Path | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def stand_in(*args: object, **options: object) -> None:
        given.append((args, options))
        raise RelockError("seen")

    monkeypatch.setattr(relock, "run_relock", stand_in)
    command = ["relock", "--repo", "a", "--records", "b", "--cycle", "1", "--reason", "c"]
    assert main([*command, "--release-wheel", "d", *more]) == 2
    options = {"reason": "c", "release_wheel": Path("d"), "candidate_wheel": wheel}
    assert given == [((Path("a"), Path("b"), 1), options)]


def test_the_defaults_of_the_function_are_the_real_ones() -> None:
    parameters = inspect.signature(run_relock).parameters
    # No parameter for an index or for resamples, and none that skips a guard.
    assert list(parameters) == [
        "repo",
        "records",
        "cycle",
        "reason",
        "release_wheel",
        "candidate_wheel",
        "clock",
    ]
    defaults = {
        name: one.default for name, one in parameters.items() if one.default is not one.empty
    }
    assert defaults == {"candidate_wheel": None, "clock": utc_now}


# 2. The push goes where the guards looked.


@pytest.mark.parametrize("case", ["other", "both", "rewritten", "two"])
def test_a_push_address_that_is_not_the_fetch_address_is_refused(
    case: str, wrong: ScorePlace
) -> None:
    elsewhere = wrong.folder / "secret-token.git"
    git(wrong.folder, "clone", "-q", "--bare", str(wrong.origin), str(elsewhere))
    config = ["config", "--add"]
    if case == "both":
        git(wrong.repo, *config, "remote.origin.pushurl", str(wrong.origin))
    if case in ("other", "both"):
        git(wrong.repo, *config, "remote.origin.pushurl", str(elsewhere))
    if case == "rewritten":
        git(wrong.repo, *config, f"url.{elsewhere}.pushInsteadOf", str(wrong.origin))
    if case == "two":
        git(wrong.repo, *config, "remote.origin.url", str(elsewhere))
    wheel = wrong.folder / "release.whl"
    with pytest.raises(CheckoutError, match="address") as error:
        run_relock(wrong.repo, wrong.records, 1, reason="Why.", release_wheel=wheel)
    assert "secret-token" not in str(error.value)
    assert TAG_1 not in git(wrong.origin, "for-each-ref") + git(elsewhere, "for-each-ref")
    assert wrong.store.pending_corrections(1) == []


# 4 and 5. The package, and the hash list.


def test_a_running_package_that_is_not_the_locks_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    relocked_on(wrong, {"src/open_evaluation/more.py": "MORE = 1\n"})
    refused("the running package is not the one at", ScoreError)


@pytest.mark.parametrize("text", [None, "# no hashes yet\n"])
@pytest.mark.parametrize("where", ["lock", "main"])
def test_no_hash_list_is_refused(
    where: str, text: str | None, wrong: ScorePlace, refused: Refused
) -> None:
    if where == "lock":
        relocked_on(wrong, {str(HASH_LIST): text})
    else:
        wrong.merge({str(HASH_LIST): text}, pull=False)
    refused("hash list", MissingHashListError)


# 6. The flags of METHOD.md.


@pytest.mark.parametrize("space", [" ", "\n", "\n\n   "])
def test_an_unconfirmed_rule_in_section_9_is_refused(
    space: str, wrong: ScorePlace, refused: Refused
) -> None:
    method = text_of(wrong, "METHOD.md")
    start = method.index("## 9. ")
    flag = FLAG.replace("the owner", f"the{space}owner")
    changed = method[:start] + method[start:].replace("confirmed", flag, 1)
    relocked_on(wrong, {"METHOD.md": changed})
    refused("section 9 of METHOD.md is still")


def test_a_method_without_section_9_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    method = text_of(wrong, "METHOD.md")
    relocked_on(wrong, {"METHOD.md": method.replace("## 9. ", "## Nine ")})
    refused("has no section 9")


def test_the_same_words_elsewhere_stop_nothing(wrong: ScorePlace) -> None:
    method = text_of(wrong, "METHOD.md")
    # Another section of the lock's file, and section 9 of a later main.
    relocked_on(wrong, {"METHOD.md": method.replace("## 9. ", f"{FLAG}\n\n## 9. ")})
    wrong.merge({"METHOD.md": method.replace("## 9. ", f"## 9. {FLAG} ")}, pull=False)
    correct(wrong)


# 7. The release, uv.lock and the installed engine.


@pytest.mark.parametrize("name", ["release.json", "uv.lock"])
def test_a_missing_engine_file_is_refused(name: str, wrong: ScorePlace, refused: Refused) -> None:
    relocked_on(wrong, {name: None})
    refused(f"has no {name}", ScoreError)


def test_a_release_that_is_not_that_of_uv_lock_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    digest = read_release(wrong.repo / "release.json").wheel_sha256
    changed = text_of(wrong, "uv.lock").replace(digest, "e" * 64)
    relocked_on(wrong, {"uv.lock": changed})
    refused("uv.lock has the engine wheel sha256 e", EngineMismatchError)


def test_a_uv_lock_without_a_wheel_from_the_index_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    changed = text_of(wrong, "uv.lock").replace('name = "openpickleball-engine"', 'name = "other"')
    relocked_on(wrong, {"uv.lock": changed})
    refused("uv.lock must have one wheel", EngineMismatchError)


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"parameter_fingerprint": "e" * 16}, "has the fingerprint"),
        ({"parameter_set": "v9"}, "has no parameter set v9"),
        ({"engine_version": "9.9.9"}, "not 9.9.9"),
    ],
)
def test_a_release_that_is_not_the_installed_engine_is_refused(
    changes: dict[str, str], why: str, wrong: ScorePlace, refused: Refused
) -> None:
    release = asdict(read_release(wrong.repo / "release.json"))
    relocked_on(wrong, {"release.json": json.dumps(release | changes)})
    refused(why, EngineMismatchError)


def test_an_engine_that_was_edited_after_its_install_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.release.metadata.files", lambda name: [])
    refused("differs from its wheel", EngineMismatchError)


def test_an_engine_that_is_not_from_the_index_is_refused(
    refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Direct:
        version = RELEASE.engine_version

        def read_text(self, name: str) -> str:
            return "{}"

    monkeypatch.setattr("open_evaluation.release.metadata.distribution", lambda name: Direct())
    refused("not from the package index", EngineMismatchError)


@pytest.mark.parametrize(
    ("version", "requires", "why"),
    [
        ("2.0.0", (), f"is version 2.0.0, not {RELEASE.engine_version} as in release.json"),
        (RELEASE.engine_version, ("numpy>=2",), "needs another package outside an extra"),
    ],
)
def test_a_release_wheel_is_refused_in_words_of_its_own(
    version: str, requires: tuple[str, ...], why: str, wrong: ScorePlace, refused: Refused
) -> None:
    """No plan and no candidate is involved, so the message must not send anybody there."""
    wheel = make_wheel(wrong.folder / "odd.whl", version=version, requires=requires)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    old = read_release(wrong.repo / "release.json").wheel_sha256
    names = ("release.json", "uv.lock")
    relocked_on(wrong, {name: text_of(wrong, name).replace(old, digest) for name in names})
    message = str(refused(why, release_wheel=wheel).value)
    assert "plan" not in message
    assert "candidate" not in message


# 8. The plan and its candidate.


@pytest.mark.parametrize(
    ("changes", "why"),
    [({"cycle": 2}, "cycle must be 1"), ({"rule": "defaults"}, "rule must be one of")],
)
def test_a_plan_that_is_not_valid_is_refused(
    changes: dict[str, object], why: str, wrong: ScorePlace, refused: Refused
) -> None:
    relocked_on(wrong, {CYCLE_JSON: cycle_json(wrong, **changes)})
    refused(f"cycles/01/cycle.json: {why}", ScoreError)


@pytest.mark.parametrize("name", [PLAN, CYCLE_JSON])
def test_a_missing_plan_file_is_refused(name: str, wrong: ScorePlace, refused: Refused) -> None:
    relocked_on(wrong, {name: None})
    refused(f"has no {name}", ScoreError)


def register_candidate(monkeypatch: pytest.MonkeyPatch, changes_parameter: bool = False) -> None:
    def never(*args: object) -> list[object]:
        raise AssertionError("the candidate was called")

    entry = InRepository(never, {"w": 0.5}, changes_parameter)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)


def with_candidate(place: ScorePlace, candidate: dict[str, object]) -> None:
    plan = cycle_json(place, rule="feature", reason="Why.", candidate=candidate)
    relocked_on(place, {CYCLE_JSON: plan})


def test_a_candidate_in_the_package_is_recorded_and_not_called(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The parity test decided at the lock which plan was used, and is not run again."""
    register_candidate(monkeypatch)
    with_candidate(wrong, in_repository(wrong))
    lock: LockRecord = correct(wrong).correction.lock
    assert lock.candidate is not None
    assert (lock.candidate.kind, lock.candidate.package_sha256) == (
        "in_repository",
        lock.package_sha256,
    )


@pytest.mark.parametrize("changes", [{"package_sha256": "0" * 64}, {"package_version": "9.9.9"}])
def test_a_package_that_is_not_the_plans_is_refused(
    changes: dict[str, str],
    wrong: ScorePlace,
    refused: Refused,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A score reports this as a difference, and a lock refuses it."""
    register_candidate(monkeypatch)
    with_candidate(wrong, in_repository(wrong, **changes))
    refused("the plan names package version", CandidateError)


def test_a_candidate_with_the_wrong_rule_is_refused(
    wrong: ScorePlace, refused: Refused, monkeypatch: pytest.MonkeyPatch
) -> None:
    register_candidate(monkeypatch, changes_parameter=True)
    with_candidate(wrong, in_repository(wrong))
    refused("cycles/01/cycle.json: ", ScoreError)


def test_a_candidate_that_the_package_does_not_have_is_refused(
    wrong: ScorePlace, refused: Refused
) -> None:
    with_candidate(wrong, in_repository(wrong))
    refused("no candidate named test", CandidateError)


def test_the_wheel_of_an_engine_candidate_is_checked(wrong: ScorePlace, refused: Refused) -> None:
    wheel = make_wheel(wrong.folder / "engine.whl")
    other = make_wheel(wrong.folder / "other.whl", edit="\n# Another one.\n")
    release = read_release(wrong.repo / "release.json")
    with_candidate(wrong, asdict(engine_candidate(wheel, built_on=release)))
    refused("--candidate-wheel is needed", CandidateError)
    refused("other.whl has the wheel sha256", CandidateError, candidate_wheel=other)
    lock = correct(wrong, candidate_wheel=wheel).correction.lock
    assert lock.candidate is not None
    assert lock.candidate.version == LATER_VERSION


# 10. The whole public file, and not only the reason.


@pytest.mark.parametrize(
    ("more", "error"),
    [
        (match_id(90), IdentifierError),
        ("C-TEST-0009", IdentifierError),
        (player(1), IdentifierError),
        (TERM, ForbiddenTermError),
    ],
)
def test_a_code_or_a_term_anywhere_in_the_public_file_is_refused(
    more: str,
    error: type[OpenEvalError],
    refused: Refused,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def leaky(correction: LockCorrection, before: LockRecord) -> str:
        return f"{render_correction(correction, before)}\nSee {more}.\n"

    monkeypatch.setattr(relock, "render_correction", leaky)
    refused("lock-r1.md", error)


def test_the_reason_of_the_plan_is_not_published(wrong: ScorePlace) -> None:
    relocked_on(wrong, {CYCLE_JSON: cycle_json(wrong, rule="none", reason="An uncommon word.")})
    done = correct(wrong)
    assert "uncommon" not in git(wrong.origin, "show", f"{done.commit}:cycles/01/lock-r1.md")


# 11. Origin did not move.


@pytest.mark.parametrize(
    "ref", [MAIN, SKIPPED, "refs/heads/lock/cycle-03", "refs/tags/cycle-01-score", TAG_1]
)
def test_any_ref_that_moves_before_the_push_stops_it(
    ref: str, wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = everything(wrong)["all records"]
    real = CommitBuilder.commit

    def late(*args: object) -> str:
        commit = real(*args)
        git(wrong.origin, "update-ref", ref, f"{LOCK_TAG}~1")
        return commit

    monkeypatch.setattr(CommitBuilder, "commit", late)
    with pytest.raises(RelockError, match="moved on origin.*Nothing was pushed"):
        correct(wrong)
    assert BRANCH_1 not in wrong.remote()
    assert everything(wrong)["all records"] == before


# 12. One atomic push that runs no hook.


def write_hook(path: Path, text: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(f"#!/bin/sh\n{text}\n")
    path.chmod(0o755)


@pytest.mark.parametrize("name", ["pre-push", "post-checkout", "pre-commit", "commit-msg"])
def test_no_hook_of_the_checkout_runs(name: str, wrong: ScorePlace) -> None:
    marker = wrong.folder / "hook-ran"
    write_hook(wrong.repo / ".git/hooks" / name, f"touch '{marker}'\nexit 1")
    done = correct(wrong)
    assert not marker.exists()
    assert wrong.remote()[TAG_1] == done.commit


@pytest.mark.parametrize("refuses", ["refs/heads/*", "refs/tags/*"])
def test_a_remote_that_refuses_one_of_the_two_gets_neither(refuses: str, wrong: ScorePlace) -> None:
    write_hook(wrong.origin / "hooks/update", f'case "$1" in {refuses}) exit 1;; esac')
    before = wrong.remote()
    with pytest.raises(RelockError, match="origin does not show the correction"):
        correct(wrong)
    assert wrong.remote() == before
    assert wrong.store.corrections(1) == {}


# 13. The names around the lock.


def test_a_gap_in_the_lock_tags_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    git(wrong.origin, "update-ref", SKIPPED, "refs/tags/cycle-02-lock")
    git(wrong.origin, "update-ref", "-d", "refs/tags/cycle-02-lock")
    refused(r"the lock tags on origin skip a cycle: they are for \[1, 3\]")


def test_a_correction_tag_is_no_gap(wrong: ScorePlace) -> None:
    """Only the locks themselves are counted."""
    git(wrong.origin, "update-ref", "refs/tags/cycle-04-lock-r1", LOCK_TAG)
    correct(wrong)


def test_an_origin_without_main_is_refused(wrong: ScorePlace, refused: Refused) -> None:
    git(wrong.origin, "update-ref", "-d", MAIN)
    refused("origin has no branch main")
