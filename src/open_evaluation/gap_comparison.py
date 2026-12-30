# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the players' own estimates say of a rating gap in one cycle (METHOD.md section 11).

rating_gap.py has the calculation and the rule. Here are the matches and ratings of a cycle that
they read, what a report may show of them, and which official reports in a row reopen the
decision. None of it is a criterion.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from open_engine import Match

from .cycle_data import CycleData
from .intervals import can_be_shown
from .predict import rate
from .published_sets import publishes
from .rating_gap import (
    LEAST_MATCHES,
    LEAST_PLAYERS,
    GapReading,
    Outcome,
    counted_matches,
    read_gap,
    reopens,
    usable_matches,
)
from .segment_groups import player_ratings_before

# Why a report has no comparison: the export had no estimates.csv, the file breaks a rule, the
# cycle has no result (section 3), or an error stopped the calculation.
NoComparison = Literal["no_file", "unreadable", "no_result", "failed"]


@dataclass(frozen=True)
class GapComparison:
    """The reading of one cycle, or why there is none.

    shows_ends says whether the report can have the ends of the interval (section 7). The two
    averages are over the players that the reading counts, and None when those are too few. The
    numbers are not rounded, and a report shows them as gap_comparison_report.py does. sets are
    the matches behind the shares, which stay private. score.py fills them in.
    """

    reading: GapReading | None = None
    why_none: NoComparison | None = None
    shows_ends: bool = False
    average_estimate: float | None = None
    average_rating: float | None = None
    sets: frozenset[frozenset[str]] = frozenset()

    def __post_init__(self) -> None:
        if (self.reading is None) == (self.why_none is None):
            raise ValueError("a comparison has either a reading or the reason why it has none")


def compare_gap(data: CycleData, estimates: Mapping[str, float]) -> GapComparison:
    """The comparison on every match through the stopping date.

    It goes by the locked release's ratings just before each match, and leaves out each match
    that the release declined. The matches behind the shares are named with publishes. score.py
    records them apart from those of the other results.
    """
    before = {
        match_id: ratings
        for match_id, ratings in player_ratings_before(data).items()
        if match_id in data.locked
    }
    reading = read_gap(data.ledger, data.cfg, estimates, before)
    counted = counted_matches(data.ledger, data.cfg, before)
    usable = usable_matches(data.ledger, data.cfg, estimates, before)
    average_estimate = average_rating = None
    if reading.players >= LEAST_PLAYERS:
        players = _with_enough(counted) & estimates.keys()
        ratings = rate(data.ledger, data.cfg, data.stop)["doubles"]
        average_estimate = _mean(estimates[player] for player in players)
        average_rating = _mean(ratings[player] for player in players)
    if reading.outcome is not Outcome.NOT_ENOUGH:
        # The main share is over the usable matches, and the check over the counted ones.
        publishes(one.match for one in usable)
        publishes(counted)
    return GapComparison(
        reading=reading,
        shows_ends=can_be_shown(usable),
        average_estimate=average_estimate,
        average_rating=average_rating,
    )


def _with_enough(counted: Iterable[Match]) -> set[str]:
    """The players that read_gap counts, of which it gives only the number."""
    played = Counter(player for match in counted for player in match.team_a + match.team_b)
    return {player for player, count in played.items() if count >= LEAST_MATCHES}


def _mean(values: Iterable[float]) -> float:
    # Sorted, because a set gives them in any order and the last bit of a sum could follow it.
    ordered = sorted(values)
    return sum(ordered) / len(ordered)


@dataclass(frozen=True)
class GapPair:
    """Two cycles whose reports are off on the same side.

    waits_for are the cycles between them that have neither an official report nor a
    declaration that they ended.
    """

    earlier: int
    later: int
    outcome: Outcome
    waits_for: tuple[int, ...] = ()


@dataclass(frozen=True)
class GapSeries:
    """The pairs in a row that reopen the decision, and those that wait for a cycle between."""

    reopened: tuple[GapPair, ...] = ()
    waiting: tuple[GapPair, ...] = ()


def gap_series(results: Mapping[int, str | None], ended: Collection[int]) -> GapSeries:
    """Every pair of official reports in a row that are off on the same side, by cycle number.

    results has each cycle with an official report, and None for one without the comparison.
    ended are the cycles that were declared ended. They are skipped, and any other cycle without
    a report is waited for.
    """
    outcomes = {
        cycle: None if word is None else Outcome(word) for cycle, word in sorted(results.items())
    }
    pairs = [
        GapPair(
            earlier,
            later,
            outcomes[later],
            tuple(cycle for cycle in range(earlier + 1, later) if cycle not in ended),
        )
        for earlier, later in pairwise(outcomes)
        if outcomes[later] is not None and reopens(outcomes[earlier], outcomes[later])
    ]
    return GapSeries(
        reopened=tuple(one for one in pairs if not one.waits_for),
        waiting=tuple(one for one in pairs if one.waits_for),
    )
