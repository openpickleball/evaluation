# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the checkouts are."""

import os
import subprocess
from pathlib import Path

from . import OpenEvalError


class GitError(OpenEvalError):
    """Git could not answer."""


def git(folder: Path, *args: str) -> bytes:
    """The output of a git command run in folder.

    Every GIT_ variable is removed, because one such as GIT_DIR would make git
    answer for another repository.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env["LC_ALL"] = "C"
    try:
        result = subprocess.run(["git", *args], cwd=folder, env=env, capture_output=True)
    except OSError as error:
        raise GitError(f"git could not run in {folder}: {error.strerror}") from error
    if result.returncode != 0:
        raise GitError(" ".join(result.stderr.decode(errors="replace").split()))
    return result.stdout


def checkout_top(folder: Path) -> Path:
    """The top folder of the checkout that holds folder."""
    return Path(os.fsdecode(git(folder, "rev-parse", "--show-toplevel").removesuffix(b"\n")))
