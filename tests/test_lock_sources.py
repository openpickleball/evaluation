# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a lock reads and where it pushes cannot differ from what was checked."""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import OpenEvalError, lock
from open_evaluation.cli import main
from open_evaluation.clock import SessionError
from open_evaluation.lock import LockError
from open_evaluation.release import read_release
from open_evaluation.terms import MissingHashListError

HASHES = "checks/forbidden-terms.sha256"
MAIN, TAG = "refs/heads/main", "refs/tags/cycle-01-lock"


def refs_of(repository: Path) -> set[str]:
    return set(git(repository, "for-each-ref", "--format=%(refname)").split())


def refuse(place: Place, error: type[OpenEvalError], reason: str) -> str:
    before = place.state()
    with pytest.raises(error, match=reason) as found:
        place.lock()
    assert place.state() == before
    return str(found.value)


# What is read comes from the commit.


def test_a_hash_list_that_git_ignores_is_no_hash_list(place: Place) -> None:
    text = (place.repo / HASHES).read_text()
    place.merge({HASHES: None})
    (place.repo / HASHES).parent.mkdir(exist_ok=True)
    (place.repo / HASHES).write_text(text)
    with (place.repo / ".git/info/exclude").open("a") as file:
        file.write("checks/\n")
    refuse(place, MissingHashListError, "no hash list")


def test_a_release_that_is_hidden_from_git_is_not_read(place: Place) -> None:
    good = (place.repo / "release.json").read_text()
    other = asdict(read_release(place.repo / "release.json")) | {"engine_version": "1.0.1"}
    place.merge({"release.json": json.dumps(other)})
    git(place.repo, "update-index", "--skip-worktree", "release.json")
    (place.repo / "release.json").write_text(good)
    refuse(place, OpenEvalError, "not 1.0.1")


def test_a_lock_file_that_is_hidden_from_git_is_not_read(place: Place) -> None:
    good = (place.repo / "uv.lock").read_text()
    place.merge({"uv.lock": good.replace('name = "openpickleball-engine"', 'name = "other"')})
    git(place.repo, "update-index", "--skip-worktree", "uv.lock")
    (place.repo / "uv.lock").write_text(good)
    refuse(place, OpenEvalError, r"uv\.lock")


@pytest.mark.parametrize("name", ["release.json", "uv.lock"])
def test_a_file_that_main_does_not_have_is_refused(name: str, place: Place) -> None:
    good = (place.repo / name).read_text()
    place.merge({name: None})
    (place.repo / name).write_text(good)
    with (place.repo / ".git/info/exclude").open("a") as file:
        file.write(f"{name}\n")
    refuse(place, OpenEvalError, name.replace(".", r"\."))


# The push goes where the guards looked.


@pytest.fixture
def elsewhere(place: Place) -> Path:
    """Another remote, whose address stands for one that holds a token."""
    folder = place.folder / "secret-token.git"
    git(place.folder, "clone", "-q", "--bare", str(place.origin), str(folder))
    return folder


@pytest.mark.parametrize("case", ["other", "both", "rewritten", "two"])
def test_a_push_address_that_is_not_the_fetch_address_is_refused(
    case: str, place: Place, elsewhere: Path
) -> None:
    config = ["config", "--add"]
    if case == "both":
        git(place.repo, *config, "remote.origin.pushurl", str(place.origin))
    if case in ("other", "both"):
        git(place.repo, *config, "remote.origin.pushurl", str(elsewhere))
    if case == "rewritten":
        git(place.repo, *config, f"url.{elsewhere}.pushInsteadOf", str(place.origin))
    if case == "two":
        git(place.repo, *config, "remote.origin.url", str(elsewhere))
    with pytest.raises(LockError, match="address") as error:
        place.lock()
    assert "secret-token" not in str(error.value)
    assert str(place.origin) not in str(error.value)
    assert refs_of(place.origin) == refs_of(elsewhere) == {MAIN}
    assert not (place.records / "locks").exists()


def test_a_push_address_that_is_the_fetch_address_is_accepted(place: Place) -> None:
    git(place.repo, "config", "remote.origin.pushurl", str(place.origin))
    place.lock()
    assert TAG in refs_of(place.origin)


# Nothing slow comes between the last look at the clock and the push.


def test_a_slow_remote_cannot_carry_a_lock_past_ten(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = lock.git
    clock = FakeClock(at(FIRST_LOCK, 9, 59))
    asked = 0

    def slow(folder: Path, *args: str, **options: object) -> bytes:
        nonlocal asked
        asked += args[0] == "ls-remote"
        if asked == 2:
            clock.now = at(FIRST_LOCK, 10)
        return real(folder, *args, **options)

    monkeypatch.setattr(lock, "git", slow)
    with pytest.raises(SessionError):
        place.lock(clock=clock)
    assert refs_of(place.origin) == {MAIN}
    assert place.store.pending(1) == []


def test_a_hook_cannot_delay_the_push(place: Place) -> None:
    hook = place.repo / ".git/hooks/pre-push"
    hook.parent.mkdir(exist_ok=True)
    marker = place.folder / "hook-ran"
    hook.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n")
    hook.chmod(0o755)
    place.lock()
    assert TAG in refs_of(place.origin)
    assert not marker.exists()


# What to do next.


def test_the_printed_command_needs_no_local_branch_and_links_the_issue(
    place: Place, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = lock.run_lock

    def now() -> datetime:
        return at(FIRST_LOCK)

    monkeypatch.setattr(
        lock, "run_lock", lambda *args, **options: real(*args, **options, clock=now)
    )
    folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
    assert main(["lock", *map(str, folders), "--cycle", "1"]) == 0
    command = capsys.readouterr().out.splitlines()[-1].partition(": ")[2]
    assert command == (
        'gh pr create --base main --head lock/cycle-01 --title "Lock cycle 1" --body "Refs #9"'
    )
