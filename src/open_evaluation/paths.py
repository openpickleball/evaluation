# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the checkouts are, and the guard that keeps private data out of them."""

import os
import subprocess
from pathlib import Path

from . import OpenEvalError


class GitError(OpenEvalError):
    """Git could not answer."""


class PrivatePathError(OpenEvalError):
    """A private path is inside a checkout, or it cannot be shown to be outside."""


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


def private_path(path: Path) -> Path:
    """The path with its symlinks resolved. Raises PrivatePathError if it is inside a checkout.

    The checkouts are every worktree of the repositories that hold the current
    folder and this package.
    """
    try:
        resolved = path.resolve()
        # Python 3.13 and later leave a symlink loop in the path; earlier ones raise.
        unresolved = any(part.is_symlink() for part in (resolved, *resolved.parents))
    except (OSError, RuntimeError):
        unresolved = True
    if unresolved:
        raise PrivatePathError(f"{path} cannot be resolved")
    for start in (Path.cwd(), Path(__file__).parent):
        for root in _worktrees(start.resolve()):
            if resolved.is_relative_to(root):
                raise PrivatePathError(
                    f"{path} is inside the checkout at {root}. Private data stays outside it."
                )
    return resolved


def _worktrees(start: Path) -> list[Path]:
    """Every worktree of the repository that holds start, or nothing when there is none."""
    checkout = next((f for f in (start, *start.parents) if (f / ".git").exists()), None)
    if checkout is None:
        return []
    try:
        listed = git(checkout, "worktree", "list", "--porcelain", "-z")
    except GitError as error:
        raise PrivatePathError(
            f"git cannot list the worktrees of {checkout}, so no path can be shown to be "
            f"outside them: {error}"
        ) from error
    fields = listed.split(b"\0")
    roots = [
        Path(os.fsdecode(field.removeprefix(b"worktree ")))
        for field in fields
        if field.startswith(b"worktree ")
    ]
    # Git lists a submodule by its git folder, so the checkout itself is added.
    return [checkout, *(root.resolve() for root in roots)]
