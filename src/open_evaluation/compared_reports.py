# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare a report with the earlier ones of its cycle, by the matches behind their results."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from . import OpenEvalError
from .published_sets import Compared, MatchSets
from .records import Records
from .run_record import RunRecord
from .typed_json import decode, encode

SETS_FILE = "published-sets.json"
FORMAT = 1


class PublishedSetsError(OpenEvalError):
    """The sets of an earlier run cannot be read by this version."""


@dataclass(frozen=True)
class PublishedSets:
    """The private record of a run's sets, and how they compared with the earlier runs.

    gap_sets are those behind the shares of the comparison with the players' own estimates. They
    are apart, because a report can lack these shares while all its other results are the same.
    """

    format: int
    differs: bool
    unknown: bool
    sets: tuple[tuple[str, ...], ...]
    gap_sets: tuple[tuple[str, ...], ...]

    @property
    def compared(self) -> Compared:
        return Compared(self.differs, self.unknown)


def sets_file(sets: MatchSets, compared: Compared, gap_sets: MatchSets = ()) -> bytes:
    return encode(
        PublishedSets(
            FORMAT, compared.differs, compared.unknown, _ordered(sets), _ordered(gap_sets)
        )
    )


def _ordered(sets: MatchSets) -> tuple[tuple[str, ...], ...]:
    return tuple(sorted(tuple(sorted(one)) for one in sets))


def read_sets(store: Records, cycle: int, run: int) -> PublishedSets:
    found = decode(PublishedSets, store.run_file(cycle, run, SETS_FILE))
    if found.format != FORMAT:
        raise PublishedSetsError(f"{SETS_FILE} of run {run} has the format {found.format}")
    return found


def compare_with_earlier(
    store: Records,
    cycle: int,
    log: Mapping[int, RunRecord],
    sets: MatchSets,
    report: str,
    gap_sets: MatchSets = (),
) -> Compared:
    """Compare the sets with those of every logged run that wrote its report.

    A report without any result has no sets, and nothing can be worked out beside it. In the same
    way gap_sets count only beside a report that has them too.
    """
    differs = unknown = False
    for run in log:
        if not (store.run_folder(cycle, run) / report).exists():
            continue
        try:
            earlier = read_sets(store, cycle, run)
        except OpenEvalError:
            unknown = True
        else:
            differs |= _differ(earlier.sets, sets) or _differ(earlier.gap_sets, gap_sets)
    return Compared(differs, unknown)


def _differ(earlier: Iterable[Iterable[str]], sets: MatchSets) -> bool:
    before = {frozenset(one) for one in earlier}
    return bool(before and sets) and before != set(sets)
