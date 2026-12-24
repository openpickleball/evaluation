# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the checkouts are, and the guard that keeps private data out of them."""

import contextlib
import os
import re
import signal
import subprocess
from pathlib import Path

from . import OpenEvalError


class GitError(OpenEvalError):
    """Git could not answer."""


# The user part runs to the last @ of the word, because a token can hold an @ or a
# slash. In bytes, only ASCII white space ends a word, as in git. The rest of the
# word is matched too, so that no word is read twice. A query or a fragment can hold
# a token as well, so the word ends before it.
_ADDRESS = re.compile(rb"(://)(?:\S*@)?([^\s?#]*)\S*")
# Ssh begins a line with the user and the host. The user can hold spaces. The ( is
# in ssh's message and not in one about a file, whose path can hold an @.
_SSH_USER = re.compile(rb"^.*@(?=[^\s@]+: Permission denied \()", re.MULTILINE)


class PrivatePathError(OpenEvalError):
    """A private path is inside a checkout, or it cannot be shown to be outside."""


def git(
    folder: Path,
    *args: str,
    stdin: bytes | None = None,
    index: Path | None = None,
    timeout: float | None = None,
) -> bytes:
    """The output of a git command run in folder.

    Every GIT_ variable is removed, because one such as GIT_DIR would make git
    answer for another repository. Git's replace refs are ignored, because one
    would show another object for a commit that a check names. With index, git
    uses that file and leaves the checkout's own index alone. With timeout, git
    has that many seconds and no terminal, so git and ssh cannot ask for a login
    there. A configured askpass program can still ask, within the same time.

    A failure raises GitError with the words of git and ssh. They can repeat the
    user part of a remote's address, which can be a token. It is removed from
    every address with :// and from ssh's refusal of a login. A rare form can
    still show it or a piece of it.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env["LC_ALL"] = "C"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        if timeout is None:
            result = subprocess.run(
                ["git", *args], cwd=folder, env=env, input=stdin, capture_output=True
            )
        else:
            result = _run_for(timeout, ["git", *args], folder, env, stdin)
    except OSError as error:
        raise GitError(f"git could not run in {folder}: {error.strerror}") from error
    if result.returncode != 0:
        message = _SSH_USER.sub(b"", _ADDRESS.sub(rb"\1\2", result.stderr))
        raise GitError(" ".join(message.decode(errors="replace").split()))
    return result.stdout


def _run_for(
    timeout: float, command: list[str], folder: Path, env: dict[str, str], stdin: bytes | None
) -> subprocess.CompletedProcess[bytes]:
    """Run a command, and after timeout seconds stop it and every process it started.

    Its own session has no terminal, so git and ssh cannot ask the user there. A
    configured askpass program can still ask, but the timeout ends that too. The
    session is also a process group, so that the end reaches the ssh or the
    helper that git started, which could otherwise go on without git. Only this
    process keeps the timeout: while it is suspended, or once it is killed,
    nothing stops the command.
    """
    late = GitError(f"git {command[1]} was stopped, because its time was up")
    if timeout <= 0:
        raise late
    with subprocess.Popen(
        command,
        cwd=folder,
        env=env,
        stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(stdin, timeout=timeout)
        except BaseException as error:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            if isinstance(error, subprocess.TimeoutExpired):
                raise late from error
            raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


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
