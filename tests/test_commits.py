# SPDX-License-Identifier: AGPL-3.0-or-later
"""Commits and remote refs, handled without the checkout. The lock tests cover most of it."""

import subprocess
from pathlib import Path

import pytest

from conftest import git, match_id
from lock_repo import TERM, Place
from open_evaluation.commits import (
    CheckoutError,
    CommitBuilder,
    check_addresses,
    check_clean,
    fetch,
    parse_refs,
    remote_refs,
)
from open_evaluation.paths import GitError
from open_evaluation.publish import IdentifierError
from open_evaluation.terms import ForbiddenTermError, term_hash

TAG = "refs/tags/cycle-01-score"
MAIN = "refs/heads/main"


def builder(place: Place, **changes: object) -> CommitBuilder:
    parts = {
        "top": place.repo,
        "folder": place.folder / "texts",
        "codes": frozenset({match_id(1)}),
        "hashes": frozenset({term_hash(TERM)}),
    }
    (place.folder / "texts").mkdir(exist_ok=True)
    return CommitBuilder(**parts | changes)


def test_a_commit_holds_the_texts_and_leaves_the_checkout_alone(place: Place) -> None:
    before = place.state()
    parent = git(place.repo, "rev-parse", "HEAD").strip()
    texts = {"cycles/01/score.json": "{}\n", "METHOD.md": "Another method.\n"}
    commit = builder(place).commit(parent, texts, "Score cycle 1", "Why.")
    assert place.state() == before
    assert git(place.repo, "rev-parse", f"{commit}^").strip() == parent
    assert git(place.repo, "diff", "--name-status", parent, commit).splitlines() == [
        "M\tMETHOD.md",
        "A\tcycles/01/score.json",
    ]
    assert git(place.repo, "show", f"{commit}:METHOD.md") == "Another method.\n"
    assert git(place.repo, "log", "-1", "--format=%B", commit).strip() == (
        "Score cycle 1\n\nWhy.\n\nSigned-off-by: Test Maintainer <maintainer@example.org>"
    )


@pytest.mark.parametrize(
    ("text", "error"), [(match_id(1), IdentifierError), (TERM, ForbiddenTermError)]
)
def test_a_text_that_may_not_be_public_makes_no_commit(
    text: str, error: type[Exception], place: Place
) -> None:
    objects = git(place.repo, "count-objects")
    with pytest.raises(error):
        builder(place).commit(git(place.repo, "rev-parse", "HEAD").strip(), {"a.md": text}, "A", "")
    assert git(place.repo, "count-objects") == objects


def test_a_checkout_with_changes_is_not_clean(place: Place) -> None:
    check_clean(place.repo)
    (place.repo / "new.txt").write_text("x")
    with pytest.raises(CheckoutError, match="has uncommitted changes or new files"):
        check_clean(place.repo)


def test_origin_must_have_one_address(place: Place) -> None:
    check_addresses(place.repo)
    git(place.repo, "remote", "set-url", "--push", "origin", str(place.folder / "elsewhere"))
    with pytest.raises(CheckoutError, match="one address") as error:
        check_addresses(place.repo)
    assert "elsewhere" not in str(error.value)


def test_an_annotated_tag_is_read_as_its_commit() -> None:
    listed = b"aaa\trefs/heads/main\nbbb\trefs/tags/one\nccc\trefs/tags/one^{}\n"
    assert parse_refs(listed) == {"refs/heads/main": "aaa", "refs/tags/one": "ccc"}
    assert parse_refs(b"") == {}


def test_only_the_refs_that_are_asked_for_are_read(place: Place) -> None:
    head = git(place.repo, "rev-parse", "HEAD").strip()
    git(place.repo, "push", "-q", "origin", f"HEAD:{TAG}", "HEAD:refs/heads/other")
    assert remote_refs(place.repo, MAIN, "refs/tags/cycle-*") == {MAIN: head, TAG: head}
    assert remote_refs(place.repo, "refs/tags/none-*") == {}


def remote_commit(place: Place, ref_name: str) -> str:
    """A commit that only the remote has, on main and under this name, with a tag of its own."""
    place.merge({"new.txt": "x"}, pull=False)
    other = place.folder / "other"
    git(other, "push", "-q", "origin", f"HEAD:{ref_name}", "HEAD:refs/tags/on-the-way")
    return git(other, "rev-parse", "HEAD").strip()


def has(place: Place, commit: str) -> bool:
    command = ["git", "-C", str(place.repo), "cat-file", "-e", commit]
    return subprocess.run(command, capture_output=True).returncode == 0


@pytest.mark.parametrize("ref_name", [TAG, MAIN])
def test_a_fetch_brings_the_commit_and_changes_no_ref(ref_name: str, place: Place) -> None:
    commit = remote_commit(place, ref_name)
    # The strongest setting that a checkout can have for tags.
    git(place.repo, "config", "remote.origin.tagOpt", "--tags")
    before = place.state()
    git_folder = place.repo / ".git"
    # An earlier fetch by hand can have left this file, which stays as it was.
    (git_folder / "FETCH_HEAD").write_text("left by hand\n")
    assert not has(place, commit)
    fetch(place.repo, ref_name)
    assert has(place, commit)
    assert git(place.repo, "show", f"{commit}:new.txt") == "x"
    assert place.state() == before
    assert (git_folder / "FETCH_HEAD").read_text() == "left by hand\n"


def test_a_fetch_makes_no_fetch_head(place: Place) -> None:
    remote_commit(place, TAG)
    head: Path = place.repo / ".git/FETCH_HEAD"
    head.unlink(missing_ok=True)
    fetch(place.repo, TAG)
    assert not head.exists()


def test_a_fetch_of_a_missing_ref_fails(place: Place) -> None:
    with pytest.raises(GitError):
        fetch(place.repo, TAG)
