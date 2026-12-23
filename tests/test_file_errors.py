# SPDX-License-Identifier: AGPL-3.0-or-later
"""An error about a file keeps its path, also when the path holds an @."""

from pathlib import Path

import pytest

from open_evaluation.paths import GitError, git


def test_a_path_with_an_at_sign_stays_whole(tmp_path: Path) -> None:
    text = "fatal: Unable to create '/home/me@corp/r/.git/index.lock': Permission denied"
    # A script stands for ssh and prints git's words, because no file is closed to root.
    script = tmp_path / "ssh"
    script.write_text(f'#!/bin/sh\necho "{text}" >&2\nexit 255\n')
    script.chmod(0o755)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "core.sshCommand", f"'{script}'")
    with pytest.raises(GitError) as error:
        git(tmp_path, "ls-remote", "host:r.git")
    assert str(error.value).startswith(f"{text} fatal: Could not read from remote")
