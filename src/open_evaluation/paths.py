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


def resolve(path: Path) -> Path | None:
    """The absolute path with every symlink followed, or None when that is not possible."""
    try:
        resolved = path.resolve()
        # Some Python versions leave a symlink loop in the path, and others raise.
        looped = any(part.is_symlink() for part in (resolved, *resolved.parents))
    # A ValueError means that the path holds a NUL.
    except (OSError, RuntimeError, ValueError):
        return None
    return None if looped else resolved


def private_path(path: Path) -> Path:
    """The path with its symlinks resolved. Raises PrivatePathError if it is inside a checkout.

    The checkouts are every worktree of the repositories that hold the current
    folder and this package, and any folder that holds a .git entry. The last is
    stricter than METHOD.md, which only keeps the data out of this repository:
    any checkout, another clone of this one included, can commit the data by
    mistake.
    """
    resolved = resolve(path)
    if resolved is None:
        raise PrivatePathError(f"{path} cannot be resolved")
    for start in (Path.cwd(), Path(__file__).parent):
        for root in _worktrees(start.resolve()):
            if resolved.is_relative_to(root):
                raise _inside(path, root)
    for folder in (resolved, *resolved.parents):
        # A broken symlink counts: it could lead to a repository again later.
        if (folder / ".git").exists(follow_symlinks=False):
            raise _inside(path, folder)
    return resolved


def require_empty(folder: Path) -> None:
    """Refuse an output folder that holds anything. It does not have to exist."""
    if folder.exists() and any(folder.iterdir()):
        raise OpenEvalError(f"{folder} is not empty. Choose a new folder.")


def _inside(path: Path, checkout: Path) -> PrivatePathError:
    return PrivatePathError(
        f"{path} is inside the checkout at {checkout}. Private data stays outside it."
    )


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
