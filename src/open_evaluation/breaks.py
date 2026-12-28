# SPDX-License-Identifier: AGPL-3.0-or-later
"""The scored matches by the longest break among their players (METHOD.md, section 11).

This says which matches are in each group, and which groups can be shown. The table gives way to
every other one, so its groups are searched against all the sums that the report has without it.

Its two numbers are of two quantities: the squared errors of the locked release and the absolute
point-share errors. One search covers both, because every published sum of absolute errors, on the
common set and on what both sides predicted, is over matches whose squared errors are summed too.
So a group that gives no few matches away there gives none away here. The sign of a point-share
error depends on the result. So a sum of absolute errors is no sum of the shares that the teams
won, and the numbers that are such sums say nothing of it.
"""

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from open_engine import Match

from .cycle_data import MIN_MATCHES, CycleData
from .eligibility import with_longest_break
from .few_sums import Factors, gives_a_few
from .segment_groups import ones, with_dates

_EDGES = (7, 14, 30, 60, 90, 180, 365)  # days, and each is inside the group that it ends
GROUPS = (
    *("0 to 7", "8 to 14", "15 to 30", "31 to 60", "61 to 90"),
    *("91 to 180", "181 to 365", "over 365"),
)


@dataclass(frozen=True)
class Breaks:
    """The scored matches of every group, also of an empty one, and the groups that are shown.

    withheld are the groups that are large enough and have no number all the same. rows are all
    the published sums of the squared errors of the locked release, with those of this table.
    """

    groups: Mapping[str, tuple[Match, ...]]
    shown: frozenset[str]
    withheld: frozenset[str]
    rows: tuple[Factors, ...]


def group_of(days: int) -> str:
    """The group of a match by its longest break."""
    return GROUPS[bisect_left(_EDGES, days)]


def find_breaks(data: CycleData, given: Sequence[Factors]) -> Breaks:
    """The groups of a cycle. given are the sums of squared errors in the rest of the report.

    The largest group comes first, and the first of equal ones.
    """
    days = {match.match_id: found for match, found in with_longest_break(data.ledger, data.cfg)}
    members: dict[str, list[Match]] = {name: [] for name in GROUPS}
    for match in data.scored:
        # The burn-in gives each scored match a break. One without any would have no group.
        if (longest := days[match.match_id]) is not None:
            members[group_of(longest)].append(match)
    rows, shown = [*given], set()
    large = [name for name in GROUPS if len(members[name]) >= MIN_MATCHES]
    for name in sorted(large, key=lambda name: -len(members[name])):
        new = with_dates(members[name], ones(members[name]))
        if not _give_a_few(new, rows):
            rows += new
            shown.add(name)
    return Breaks(
        groups={name: tuple(matches) for name, matches in members.items()},
        shown=frozenset(shown),
        withheld=frozenset(large) - shown,
        rows=tuple(rows),
    )


def _give_a_few(new: Sequence[Factors], given: Sequence[Factors]) -> bool:
    """Whether one of these rows leaves 1 to 19 matches with those before it."""
    return any(gives_a_few(row, [*given, *new[:place]]) for place, row in enumerate(new))
