# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results of singles and of rally matches, for information only (METHOD.md section 11).

No number here is over two groups, and none is over matches of side-out doubles. So within a
group only its total and the part that the engine's defaults predicted could be subtracted. The
one number over several groups is the share won by the submitting team (play_checks).

What is left out never depends on who won a match.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace

from open_engine import Match

from .cycle_data import MIN_GROUP_MATCHES, MIN_MATCHES, CycleData, GroupMatches
from .eligibility import SIDE_OUT_DOUBLES, Group
from .engine_run import Prediction
from .few_sums import Factors, gives_a_few
from .intervals import RESAMPLES
from .rows import Estimate, Predicted, Row, Table, build_rows, withheld_estimate
from .segment_groups import favourites
from .withheld import DEFAULTS

FAVOURITES_WITHHELD = (
    "Its accuracy and its favourite-side bias are withheld, because beside those of the locked "
    "release they would tell how a few matches ended."
)
# The numbers in which a match counts for or against the favourite of the row.
_BY_FAVOURITE = ("accuracy", "favourite_bias")


@dataclass(frozen=True)
class GroupResult:
    """The rows of one group, or None with fewer than 100 scored matches.

    favourite_chance is the mean chance that the locked release gave its favourite, on the
    matches of the table. The accuracy of the locked release says how often that one won.
    """

    group: Group
    table: Table | None
    favourite_chance: float | None


def build_group_results(data: CycleData, resamples: int = RESAMPLES) -> tuple[GroupResult, ...]:
    """The result of each group. There is none when side-out doubles have too few matches."""
    if data.too_few:
        return ()
    return tuple(_result(data, one, resamples) for one in data.groups)


def shown_matches(data: CycleData) -> list[tuple[Match, ...]]:
    """The matches of each group that has numbers. All its numbers are on the same ones."""
    return [_common(one) for one in _shown(data)]


def group_wins(data: CycleData) -> Iterator[Factors]:
    """The factor of each match in every published count of wins of these groups.

    They are those of the locked release and of the engine's defaults.
    """
    for one in _shown(data):
        yield favourites(_common(one), one.locked)
        if not _counts_only(one) and not _hides_favourites(one):
            yield favourites(_common(one), one.default)


def _shown(data: CycleData) -> list[GroupMatches]:
    if data.too_few:
        return []
    return [one for one in data.groups if len(one.scored) >= MIN_GROUP_MATCHES]


def _by_default(one: GroupMatches) -> tuple[Match, ...]:
    return tuple(match for match in one.scored if match.match_id in one.default)


def _counts_only(one: GroupMatches) -> bool:
    """Whether the defaults get counts only, by the rule of METHOD.md section 7."""
    predicted = len(_by_default(one))
    return predicted < MIN_MATCHES or 0 < len(one.scored) - predicted < MIN_MATCHES


def _common(one: GroupMatches) -> tuple[Match, ...]:
    return one.scored if _counts_only(one) else _by_default(one)


def _hides_favourites(one: GroupMatches) -> bool:
    """Whether two numbers of the two sides together give those of 1 to 19 matches.

    The sum of the accuracies counts the matches in which both have one favourite, and their
    difference the others. A group is small, so either can be a few matches. The two biases do
    the same with the shares of the points. Both numbers go in either case.
    """
    common = _common(one)
    locked, default = favourites(common, one.locked), favourites(common, one.default)
    if gives_a_few(default, [locked], wins=True):
        return True
    locked, default = _bias_signs(common, one.locked), _bias_signs(common, one.default)
    return gives_a_few(default, [locked])


def _bias_signs(matches: Iterable[Match], predictions: Mapping[str, Prediction]) -> Factors:
    """The factors of team A's shares in metrics.favourite_bias, which has no even call."""
    return {
        match.match_id: 1 if predictions[match.match_id].expected >= 0.5 else -1
        for match in matches
    }


def _result(data: CycleData, one: GroupMatches, resamples: int) -> GroupResult:
    if len(one.scored) < MIN_GROUP_MATCHES:
        return GroupResult(one.group, None, None)
    found = Predicted(
        group=one.group,
        scored=one.scored,
        locked=one.locked,
        default=one.default,
        history_eligible=one.history_eligible,
        withheld=_counts_only(one),
    )
    table = build_rows(data, found, resamples)
    if not found.withheld and _hides_favourites(one):
        rows = tuple(_no_favourites(row) if row.name == DEFAULTS else row for row in table.rows)
        table = replace(table, rows=rows)
    chances = [one.locked[match.match_id].win_probability for match in table.common]
    mean = sum(max(chance, 1 - chance) for chance in chances) / len(chances)
    return GroupResult(one.group, table, mean)


def _no_favourites(row: Row) -> Row:
    def hidden(estimates: Mapping[str, Estimate]) -> dict[str, Estimate]:
        return {
            name: withheld_estimate(one.matches) if name in _BY_FAVOURITE else one
            for name, one in estimates.items()
        }

    return replace(
        row,
        note=FAVOURITES_WITHHELD,
        metrics=hidden(row.metrics),
        differences=hidden(row.differences),
    )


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
