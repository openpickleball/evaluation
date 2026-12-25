# SPDX-License-Identifier: AGPL-3.0-or-later
"""When GitHub shows that a lock was published, and whether it was in time.

METHOD.md section 8 goes by the public activity log of the repository. The functions behind
the commands take the question as a parameter, as with the package index, so that tests
never reach the network. The commands never pass one, and no option changes it.
"""

import json
import re
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from http.client import HTTPException
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request

from . import OpenEvalError
from .clock import CLOSING_HOUR
from .commits import origin_address
from .cycle_plan import cycle_label
from .package_index import PackageIndexError, own_opener
from .paths import GitError

_TIMEOUT = 30.0  # seconds
# How long the question may hold up a command that has more to do.
ANSWER_WAIT = 5.0  # seconds
_KIND = "branch_creation"
# The first event decides, so one page is enough.
_QUESTION = f"activity_type={_KIND}&direction=asc&per_page=100"
# Without a version, because GitHub needs a name and nothing else about this computer.
_HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "Python-urllib"}
_ON_GITHUB = re.compile(r"(?:[a-z]+://)?(?:[a-z0-9-]+\.)*github\.com(?:[:/].*)?", re.IGNORECASE)
_REPOSITORY = re.compile(
    r"(?:https://github\.com/|ssh://(?:ssh\.)?github\.com(?::[0-9]+)?/|github\.com:/?)"
    r"(?P<owner>[a-z0-9-]+)/(?P<name>(?!\.{1,2}(?:/|$))[a-z0-9_.-]+?)(?:\.git)?/?",
    re.IGNORECASE,
)
_COMMIT = re.compile("[0-9a-f]{40}|[0-9a-f]{64}")


class LockTimeError(OpenEvalError):
    """GitHub gave no usable answer, so nothing is known about the time of a lock."""


class NotOnGitHubError(LockTimeError):
    """The address of origin is on another host, so there is nobody to ask."""


class UncountedLockError(OpenEvalError):
    """GitHub shows that a lock never counts."""


# When the branch of a lock was first created. It takes the address of origin, the full name
# of the branch, and the commit of the lock's tag. It raises UncountedLockError when the branch
# was first created at another commit, and LockTimeError when nothing shows the time.
type LockTimes = Callable[[str | None, str, str], datetime]


class _NoRedirect(HTTPRedirectHandler):
    """Leave a redirect as the error that it is here. It could lead to any other host."""

    def redirect_request(self, *args: object, **given: object) -> None:
        return None


def ask_github(address: str | None, ref: str, commit: str) -> datetime:
    """The first creation of a branch in GitHub's public activity log. See LockTimes."""
    asked = (
        f"https://api.github.com/repos/{_repository(address)}/activity"
        f"?ref={quote(ref, safe='')}&{_QUESTION}"
    )
    try:
        opener = own_opener(_NoRedirect())
        with opener.open(Request(asked, headers=_HEADERS), timeout=_TIMEOUT) as reply:
            data = reply.read()
    except (OSError, HTTPException, PackageIndexError) as error:
        raise LockTimeError(f"GitHub did not say when {ref} was created: {error}") from error
    return parse_activity(data, ref, commit)


def _repository(address: str | None) -> str:
    """The owner and the name in an address, as origin_address gives it."""
    if address is not None and not _ON_GITHUB.fullmatch(address):
        raise NotOnGitHubError("origin is not on github.com, so nothing can show the time")
    found = _REPOSITORY.fullmatch(address or "")
    if found is None:
        raise LockTimeError(
            "the address of origin is not one that names a repository on github.com, such as "
            "https://github.com/OWNER/REPO"
        )
    return f"{found['owner']}/{found['name']}"


def parse_activity(data: bytes, ref: str, commit: str) -> datetime:
    """The first creation of the branch in GitHub's JSON, oldest event first. See LockTimes."""
    try:
        events = json.loads(data)
        if not isinstance(events, list):
            raise TypeError("not a list")
        found = [(_time_of(one), _is_creation(one, ref), _commit_of(one)) for one in events]
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise LockTimeError(
            "GitHub's answer is not of the expected form, so nothing can be read from it"
        ) from None
    if any(later[0] < earlier[0] for earlier, later in pairwise(found)):
        raise LockTimeError("GitHub's answer is not in order of time, so its first event is unsure")
    first = next(((moment, at) for moment, is_creation, at in found if is_creation), None)
    if first is None:
        raise LockTimeError(f"GitHub lists no creation of {ref}")
    moment, at = first
    if at != commit:
        raise UncountedLockError(
            f"GitHub shows that {ref} was first created at {at}, and the lock is at {commit}"
        )
    return moment


def _is_creation(event: Any, ref: str) -> bool:
    kind, name = event["activity_type"], event["ref"]
    if not (isinstance(kind, str) and isinstance(name, str)):
        raise TypeError("a field is not text")
    return (kind, name) == (_KIND, ref)


def _commit_of(event: Any) -> str:
    if not _COMMIT.fullmatch(event["after"]):
        raise ValueError("not a commit")
    return event["after"]


def _time_of(event: Any) -> datetime:
    moment = datetime.fromisoformat(event["timestamp"])
    if moment.utcoffset() is None:
        raise ValueError("the time has no UTC offset")
    return moment.astimezone(UTC)


def within(seconds: float, ask: LockTimes) -> LockTimes:
    """The same question, given up with a LockTimeError when it takes longer than this.

    The time limit of a connection is one for each step, and all of them together could use
    up a session. A question that is given up ends with this process.
    """

    def limited(address: str | None, ref: str, commit: str) -> datetime:
        found: list[datetime | OpenEvalError] = []

        def run() -> None:
            try:
                found.append(ask(address, ref, commit))
            except OpenEvalError as error:
                found.append(error)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(seconds)
        match found:
            case [datetime() as moment]:
                return moment
            case [OpenEvalError() as error]:
                raise error
            case _:
                raise LockTimeError(f"there was no answer within {seconds:g} seconds")

    return limited


def is_late(published: datetime, lock_date: date) -> bool:
    """Whether a lock was published too late to count (METHOD.md section 8)."""
    return published >= datetime.combine(lock_date, time(CLOSING_HOUR), UTC)


def published_in_time(
    top: Path, cycle: int, commit: str, lock_date: date, ask: LockTimes
) -> datetime:
    """When the lock at this commit was published, once GitHub shows that it counts.

    Raises UncountedLockError when it never counts, and LockTimeError when nothing shows it.
    """
    ref = f"refs/heads/lock/cycle-{cycle_label(cycle)}"
    try:
        address = origin_address(top)
    except GitError as error:
        raise LockTimeError(f"origin has no address: {error}") from error
    published = ask(address, ref, commit)
    if is_late(published, lock_date):
        raise UncountedLockError(
            f"GitHub shows that the lock of cycle {cycle} was published at "
            f"{published:%Y-%m-%d %H:%M:%S} UTC, and that had to be before {CLOSING_HOUR}:00 UTC "
            f"on {lock_date}"
        )
    return published
