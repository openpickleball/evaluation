# SPDX-License-Identifier: AGPL-3.0-or-later
"""No error message shows the user part of an address, which can be a token."""

from pathlib import Path

import pytest

from lock_repo import Place
from open_evaluation.lock import LockError
from open_evaluation.paths import GitError, git


def git_error(folder: Path, text: str, timeout: float | None) -> str:
    """The message of a real git failure that repeats text."""
    git(folder, "init", "-q")
    with pytest.raises(GitError) as error:
        git(folder, "show-ref", "--verify", text, timeout=timeout)
    return str(error.value)


@pytest.mark.parametrize("timeout", [None, 30])
@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("https://FAKETOKEN@host/r.git", "https://host/r.git"),
        ("https://FAKETOKEN@host:8080", "https://host:8080"),
        ("https://user:FAKETOKEN@host/r.git", "https://host/r.git"),
        ("https://:FAKETOKEN@host/r.git", "https://host/r.git"),
        ("https://FAKETOKEN%2Fa%40b%20c@host/r.git", "https://host/r.git"),
        ("https://FAKE@TOKEN@host/r.git", "https://host/r.git"),
        ("https://user:FAKE/TOKEN@host/r.git", "https://host/r.git"),
        ("ssh://FAKETOKEN@host/r.git", "ssh://host/r.git"),
        (
            "from https://FAKETOKEN@one/a to HTTPS://user:FAKETOKEN@two/b",
            "from https://one/a to HTTPS://two/b",
        ),
    ],
)
def test_the_user_part_of_an_address_is_removed(
    tmp_path: Path, text: str, shown: str, timeout: float | None
) -> None:
    assert git_error(tmp_path, text, timeout) == f"fatal: '{shown}' - not a valid ref"


@pytest.mark.parametrize(
    "text",
    [
        "no address here",
        "ask someone@example.org about https://host/r.git",
        "https://host/r.git, or ask someone@example.org",
        "git@host:path/r.git",
    ],
)
def test_other_text_stays_readable(tmp_path: Path, text: str) -> None:
    assert git_error(tmp_path, text, None) == f"fatal: '{text}' - not a valid ref"


def test_a_refused_lock_shows_no_token(place: Place) -> None:
    place.assert_local()
    hook = place.origin / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    address = "https://user:FAKETOKEN@host/r.git"
    hook.write_text(f"#!/bin/sh\necho 'no login for {address}' >&2\nexit 1\n")
    hook.chmod(0o755)
    with pytest.raises(LockError, match="the push failed") as error:
        place.lock()
    assert "no login for https://host/r.git" in str(error.value)
    assert "FAKETOKEN" not in str(error.value)
