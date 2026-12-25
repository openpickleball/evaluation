# SPDX-License-Identifier: AGPL-3.0-or-later
"""delete-exports shows which origin it went by, and never what an address holds besides."""

import shutil
from pathlib import Path

import pytest

from conftest import git
from lock_repo import at
from open_evaluation import commits
from open_evaluation.count import CountError, run_count
from open_evaluation.paths import GitError
from open_evaluation.paths import git as run_git
from retention_repo import LAST, LATER, WEEKLY, Kept, plan, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures

TOKEN = "invented-token-0123"


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        (f"https://{TOKEN}@host.example/a/b.git", "https://host.example/a/b.git"),
        (f"https://user:{TOKEN}@host.example:8443/a/b.git", "https://host.example:8443/a/b.git"),
        (f"https://host.example/a/b.git?key={TOKEN}", "https://host.example/a/b.git"),
        (f"https://host.example/a/b.git#{TOKEN}", "https://host.example/a/b.git"),
        (f"https://u:{TOKEN}@host.example/a?k={TOKEN}#{TOKEN}", "https://host.example/a"),
        ("https://host.example/a/b.git", "https://host.example/a/b.git"),
        (f"ssh://{TOKEN}@host.example:22/a/b.git", "ssh://host.example:22/a/b.git"),
        (f"ssh://git:{TOKEN}@[::1]:22/a/b.git", "ssh://[::1]:22/a/b.git"),
        ("git@host.example:a/b.git", "host.example:a/b.git"),
        (f"{TOKEN}@host.example:a/b.git", "host.example:a/b.git"),
        ("/srv/git/b.git", "/srv/git/b.git"),
        ("../b.git", "../b.git"),
        ("file:///srv/git/b.git", "file:///srv/git/b.git"),
    ],
)
def test_an_address_is_shown_without_its_credentials(address: str, shown: str) -> None:
    assert commits.public_address(address) == shown


@pytest.mark.parametrize(
    "address",
    [
        f"https://user:{TOKEN}/more@host.example/a.git",
        f"https://user:12/{TOKEN}@host.example/a.git",
        f"https://{TOKEN}#more@host.example/a.git",
        f"https://{TOKEN}?more@host.example/a.git",
        f"https://user:{TOKEN}@more@host.example/a.git",
        f"https://host.example/a.git?key={TOKEN}@more",
        f"https://host.example/a%3Fkey={TOKEN}",
        f"https://host.example/a.git;key={TOKEN}",
        f"https://host.example\\{TOKEN}@other.example/a.git",
        f"https://host.example:{TOKEN}/a.git",
        f"https:///{TOKEN}@host.example/a.git",
        f"user:{TOKEN}@host.example:a/b.git",
        f"git@host.example:a/b.git?key={TOKEN}",
        f"/srv/{TOKEN}@host/b.git",
        f"/srv/b.git?key={TOKEN}",
        f"/srv/b.git#{TOKEN}",
        f"ext::sh -c {TOKEN}",
        f"helper::https://{TOKEN}@host.example/a.git",
        f"https://host.example/a.git {TOKEN}",
        f"https://host.example/a.git\n{TOKEN}",
        "",
    ],
)
def test_an_address_that_is_not_certain_is_not_shown(address: str) -> None:
    assert commits.public_address(address) is None


@pytest.mark.parametrize("rest", ["?key=", "#", "?a=b#"])
def test_an_error_of_git_holds_no_query_or_fragment(rest: str, tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    # Nothing listens on port 1.
    address = f"https://user:{TOKEN}@127.0.0.1:1/a.git{rest}{TOKEN}"
    with pytest.raises(GitError) as error:
        run_git(tmp_path, "ls-remote", address)
    assert TOKEN not in str(error.value)
    assert "127.0.0.1:1/a.git" in str(error.value)


@pytest.mark.parametrize("more", [(), ("--delete",)])
def test_the_origin_is_shown_before_anything_goes(
    more: tuple[str, ...], kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_command(kept, LATER, *more) == 0
    lines = capsys.readouterr().out.splitlines()
    [shown] = [number for number, line in enumerate(lines) if str(kept.origin) in line]
    main = git(kept.origin, "rev-parse", "main").strip()
    assert main[:12] in lines[shown]
    first = min(n for n, line in enumerate(lines) if line.startswith(("due: ", "deleted: ")))
    assert shown < first


def test_an_uncertain_address_is_told_and_not_shown(
    kept: Kept, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = kept.folder / f"{TOKEN}@host"
    kept.origin.rename(folder)
    git(kept.repo, "remote", "set-url", "origin", str(folder))
    assert run_command(kept, LATER) == 0
    output = capsys.readouterr()
    assert TOKEN not in output.out + output.err
    assert "cannot be shown" in output.out


def without_origin(kept: Kept, tmp_path: Path) -> Kept:
    """Another repository, which has none of the plans and tags."""
    other = Kept(tmp_path / "other")
    other.folder.mkdir()
    git(other.folder, "init", "-q", "--bare", "-b", "main", str(other.origin))
    git(other.folder, "init", "-q", "-b", "main", str(other.repo))
    git(other.repo, "commit", "-q", "--allow-empty", "-m", "Other")
    git(other.repo, "remote", "add", "origin", str(other.origin))
    git(other.repo, "push", "-q", "origin", "main")
    return other


def test_before_the_first_lock_a_wrong_repository_makes_nothing_due(
    kept: Kept, tmp_path: Path
) -> None:
    """No count can be recorded before a lock, so no weekly export is ever followed by one."""
    other = without_origin(kept, tmp_path)
    other.store.keep_export(WEEKLY)
    data = tmp_path / "data"
    data.mkdir()
    (data / "matches.csv").write_bytes(WEEKLY.matches)
    with pytest.raises(CountError, match="no cycle is locked"):
        run_count(data, other.store.root, clock=lambda: at(LAST, hour=9))
    found = other.read(LATER)
    assert found.due == ()
    assert [one.data_version for one in found.kept] == [WEEKLY.data_version]


def test_after_the_first_lock_a_repository_without_its_tag_is_refused(
    kept: Kept, tmp_path: Path
) -> None:
    other = without_origin(kept, tmp_path)
    shutil.copytree(kept.store.root, other.store.root)
    before = other.state_of_records()
    assert run_command(other, LATER, "--delete") == 2
    assert other.state_of_records() == before


def test_a_fork_with_the_same_locks_and_an_old_main_is_not_noticed_but_shown(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    """The known limit: its main lacks the plan that names the weekly export."""
    fork = kept.folder / "fork.git"
    shutil.copytree(kept.origin, fork)
    kept.publish({"cycles/03/cycle.json": plan(3, WEEKLY.data_version)})
    due = {one.data_version for one in kept.read(LATER).due}
    assert WEEKLY.data_version not in due
    git(kept.repo, "remote", "set-url", "origin", str(fork))
    assert run_command(kept, LATER) == 0
    out = capsys.readouterr().out
    assert f"due: export {WEEKLY.data_version}" in out
    assert str(fork) in out
