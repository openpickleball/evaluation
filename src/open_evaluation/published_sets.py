# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which matches a report gives results for.

METHOD.md section 14 has every run of a cycle published. When a set of matches in one
report is another one in the next, a reader can work out results of the matches that
differ. The functions that compute the published results name their matches here, so the
sets cannot drift apart from the tables. They hold codes and stay private.
"""

from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from open_engine import Match

type MatchSets = Collection[frozenset[str]]


@dataclass(frozen=True)
class Compared:
    """How a report compares with the others of its cycle.

    differs says that a set of matches is another one than in at least one of them, and
    unknown that at least one of them could not be compared.
    """

    differs: bool = False
    unknown: bool = False


_recording: ContextVar[set[frozenset[str]] | None] = ContextVar("recording", default=None)


@contextmanager
def recorded_sets() -> Iterator[set[frozenset[str]]]:
    """Every set that is named while this is open."""
    found: set[frozenset[str]] = set()
    token = _recording.set(found)
    try:
        yield found
    finally:
        _recording.reset(token)


def publishes(matches: Iterable[Match]) -> None:
    """Name the matches of a result that a report shows. An empty set shows nothing."""
    found = _recording.get()
    if found is not None and (ids := frozenset(match.match_id for match in matches)):
        found.add(ids)
