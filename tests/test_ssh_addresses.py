# SPDX-License-Identifier: AGPL-3.0-or-later
"""The user part of an address stays out of the forms that ssh and odd tokens give it."""

import time
from pathlib import Path

import pytest

from open_evaluation.paths import GitError, git

REFUSED = "Permission denied (publickey,password)."
# Ssh gets the user and the host in one argument, and its messages end in CR LF.
SSH = f"""#!/bin/sh
for word; do case "$word" in *@*) address=$word ;; esac; done
printf 'A line before.\\r\\n%s: {REFUSED}\\r\\n' "$address" >&2
exit 255
"""


def error_with(folder: Path, script: str, address: str = "host:r.git") -> str:
    """The message of a git failure where script stands for ssh. Nothing is contacted."""
    ssh = folder / "ssh"
    ssh.write_text(script)
    ssh.chmod(0o755)
    git(folder, "init", "-q")
    git(folder, "config", "core.sshCommand", f"'{ssh}'")
    with pytest.raises(GitError) as error:
        git(folder, "ls-remote", address)
    return str(error.value)


@pytest.mark.parametrize(
    "address",
    [
        "ssh://FAKETOKEN@host/r.git",
        "ssh://user:FAKETOKEN@host/r.git",
        "ssh://FAKE@TOKEN@host/r.git",
        "ssh://FAKE%20TOKEN@host/r.git",
        "FAKETOKEN@host:r.git",
        "FAKE TOKEN@host:r.git",
        "git@host:r.git",
    ],
)
def test_a_login_that_ssh_refuses_shows_no_user(tmp_path: Path, address: str) -> None:
    message = error_with(tmp_path, SSH, address)
    assert message.startswith(f"A line before. host: {REFUSED} fatal: Could not read from remote")


@pytest.mark.parametrize("space", ["\u00a0", "\u2003", "\u3000"])
def test_a_space_that_is_not_ascii_does_not_end_the_user_part(tmp_path: Path, space: str) -> None:
    git(tmp_path, "init", "-q")
    with pytest.raises(GitError) as error:
        git(tmp_path, "show-ref", "--verify", f"https://FAKE{space}TOKEN@host/r.git")
    assert str(error.value) == "fatal: 'https://host/r.git' - not a valid ref"


def test_other_words_about_a_login_stay_readable(tmp_path: Path) -> None:
    text = "Permission denied. Write to someone@example.org: they know git@host:r.git."
    script = f"#!/bin/sh\necho '{text}' >&2\nexit 255\n"
    assert error_with(tmp_path, script).startswith(f"{text} fatal:")


@pytest.mark.parametrize("piece", ["://", "@", "a", "a@", "a://b@", "@a: Permission denie", "@\n"])
def test_a_long_message_takes_no_time(tmp_path: Path, piece: str) -> None:
    (tmp_path / "long").write_text(piece * (200_000 // len(piece)))
    began = time.monotonic()
    error_with(tmp_path, f"#!/bin/sh\ncat '{tmp_path / 'long'}' >&2\nexit 255\n")
    assert time.monotonic() - began < 2
