# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results of singles and of rally matches, for information only (METHOD.md section 11).

No number here is over two groups, and none is over matches of side-out doubles. All numbers of a
group are on one set of matches, its basis, so no total can be subtracted from another.

The scores use the chances themselves. So a few matches must not stand out in them, for one system
alone or for two together, and chances within stand_outs.SAME of each other count as equal. basis
tests two relations: near 0.5, and near the other system. What the favourites of two systems tell
together is tested in withheld.hides_favourites. Other patterns in the predictions can still give
a few matches away. METHOD.md section 3 accepts that and names examples.

The one number over several groups is the share won by the submitting team (play_checks).

What is left out never depends on who won a match.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from open_engine import Match

from .cycle_data import MIN_GROUP_MATCHES, MIN_GROUP_PLAYERS, MIN_MATCHES, CycleData, GroupMatches
from .eligibility import SIDE_OUT_DOUBLES, Group
from .few_sums import Factors
from .intervals import RESAMPLES
from .rows import Predicted, Table, build_rows, no_favourites
from .stand_outs import (
    favourites,
    nearly_all_even,
    nearly_same_chances,
    nearly_same_shares,
)
from .withheld import DEFAULTS, hides_favourites


@dataclass(frozen=True)
class GroupResult:
    """The rows of one group, or None when it cannot have numbers (Basis.lacking).

    favourite_chance is the mean chance that the locked release gave its favourite, on the
    matches of the table. The accuracy of the locked release says how often that one won.
    """

    group: Group
    table: Table | None
    favourite_chance: float | None


def build_group_results(data: CycleData, resamples: int = RESAMPLES) -> tuple[GroupResult, ...]:
    """The result of each group. There is none when side-out doubles have no result."""
    if data.no_result is not None:
        return ()
    return tuple(_result(data, one, resamples) for one in data.groups)


# Why matches cannot have the numbers of a group: they are too few, their players are too few, or
# the locked release called all but a few of them even.
type Lacking = Literal["matches", "players", "even"]
# Why the engine's defaults have only counts: they declined a few, they predicted none, they called
# all but a few even, they gave all but a few the chance or the share of the locked release, or the
# matches without the ones that they declined cannot have numbers.
type CountsOnly = Lacking | Literal["few", "none", "own_even", "same_chance", "same_share"]


@dataclass(frozen=True)
class Basis:
    """The matches that every number of a group is on, and whether it has numbers at all.

    lacking says why the group has none, or None when it has.

    counts_only says why the engine's defaults have only counts, or None when they have numbers.
    Then the matches are all the scored ones.
    """

    matches: tuple[Match, ...]
    lacking: Lacking | None
    counts_only: CountsOnly | None

    @property
    def shown(self) -> bool:
        return self.lacking is None


def basis(one: GroupMatches) -> Basis:
    """The one place that chooses the matches of a group. It never reads who won."""
    predicted = tuple(match for match in one.scored if match.match_id in one.default)
    why = _counts_only(one, predicted)
    matches = predicted if why is None else one.scored
    return Basis(matches, _lacking(one, matches), why)


def _counts_only(one: GroupMatches, predicted: Sequence[Match]) -> CountsOnly | None:
    if 0 < len(one.scored) - len(predicted) < MIN_MATCHES:
        return "few"
    if one.scored and not predicted:
        return "none"
    if (lacking := _lacking(one, predicted)) is not None:
        return lacking
    if nearly_all_even(predicted, one.default):
        return "own_even"
    if nearly_same_chances(predicted, one.locked, one.default):
        return "same_chance"
    if nearly_same_shares(predicted, one.locked, one.default):
        return "same_share"
    return None


def _lacking(one: GroupMatches, matches: Sequence[Match]) -> Lacking | None:
    """Why these matches cannot have numbers (METHOD.md section 3), or None."""
    if len(matches) < MIN_GROUP_MATCHES:
        return "matches"
    players = {player for match in matches for player in match.team_a + match.team_b}
    if len(players) < MIN_GROUP_PLAYERS:
        return "players"
    return "even" if nearly_all_even(matches, one.locked) else None


def shown_matches(data: CycleData) -> list[tuple[Match, ...]]:
    """The matches of each group that has numbers. All its numbers are on the same ones."""
    return [found.matches for _, found in _shown(data)]


def group_wins(data: CycleData) -> Iterator[Factors]:
    """The factor of each match in every published count of wins of these groups.

    They are those of the locked release and of the engine's defaults.
    """
    for one, found in _shown(data):
        yield favourites(found.matches, one.locked)
        if found.counts_only is None and not _hides_favourites(one, found.matches):
            yield favourites(found.matches, one.default)


def _shown(data: CycleData) -> list[tuple[GroupMatches, Basis]]:
    if data.no_result is not None:
        return []
    return [(one, found) for one in data.groups if (found := basis(one)).shown]


def _hides_favourites(one: GroupMatches, common: Sequence[Match]) -> bool:
    """Whether two numbers of the two sides together give those of 1 to 19 matches."""
    return hides_favourites((common, one.default), [(common, one.locked)])


def _result(data: CycleData, one: GroupMatches, resamples: int) -> GroupResult:
    chosen = basis(one)
    if not chosen.shown:
        return GroupResult(one.group, None, None)
    found = Predicted(
        group=one.group,
        scored=one.scored,
        locked=one.locked,
        default=one.default,
        history_eligible=one.history_eligible,
        withheld=chosen.counts_only is not None,
    )
    table = build_rows(data, found, resamples)
    if not found.withheld and _hides_favourites(one, chosen.matches):
        rows = tuple(no_favourites(row) if row.name == DEFAULTS else row for row in table.rows)
        table = replace(table, rows=rows)
    chances = [one.locked[match.match_id].win_probability for match in table.common]
    mean = sum(max(chance, 1 - chance) for chance in chances) / len(chances)
    return GroupResult(one.group, table, mean)


@dataclass(frozen=True)
class MatchCounts:
    """The plain counts of a group, which tell nothing of any result."""

    group: Group
    in_window: int
    eligible: int
    scored: int
    history_eligible: int


def counts_by_group(data: CycleData) -> list[MatchCounts]:
    """The counts of all four groups, side-out doubles first."""
    doubles = MatchCounts(
        SIDE_OUT_DOUBLES,
        sum(SIDE_OUT_DOUBLES.has(match) for match in data.window),
        len(data.eligible_window),
        len(data.scored),
        data.history_eligible,
    )
    return [
        doubles,
        *(
            MatchCounts(
                one.group, len(one.window), len(one.eligible), len(one.scored), one.history_eligible
            )
            for one in data.groups
        ),
    ]
