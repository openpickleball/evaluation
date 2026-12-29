# SPDX-License-Identifier: AGPL-3.0-or-later
"""How fast ratings settle and how much they move: METHOD.md section 11, for information.

The definitions are those of the first evaluation, for overall doubles. Section 13
allows no more than quartiles, and only for a group of at least 20 members.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import pairwise

from open_engine import Config, Match, Player, RatingEngine, RatingFormat, ledger_order, replay

from .metrics import spearman
from .quartiles import MIN_MEMBERS, Quartiles, quartiles

SETTLE_MIN_MATCHES = 30
SETTLE_LAST = 10  # the later level is the mean rating after this many last matches
# The 0.25 of the first evaluation, in the rating units of v2: its scale is 2.28 times that of v1.
SETTLE_WITHIN = 0.57
SETTLE_CHECKPOINTS = (1, 3, 5, 10, 15, 20, 25, 30)
STABLE_MIN_MATCHES = 10
_WEEK = timedelta(days=7)


@dataclass(frozen=True)
class Checkpoint:
    """How far the players' ratings are from their later level after this many matches."""

    after: int
    distance: Quartiles


@dataclass(frozen=True)
class Settling:
    """How soon the ratings of the players with at least 30 matches settle.

    matches_to_settle is None when fewer than 20 of them settled. How many did is not here:
    the players of one cycle are in the next one too, so two exact numbers would tell
    whether the rating of a player who came in between settled.
    """

    players: int
    checkpoints: tuple[Checkpoint, ...]
    matches_to_settle: Quartiles | None


@dataclass(frozen=True)
class Stability:
    """How much the ratings of players with at least 10 earlier matches move in a week.

    The members of weekly_change are distinct players who played, and those of
    rank_correlation are weeks. A group that is too small gives None.
    """

    weekly_change: Quartiles | None
    rank_correlation: Quartiles | None


@dataclass(frozen=True)
class Rated:
    """A player's overall doubles rating and the matches behind it."""

    rating: float
    played: int


def trajectories(ledger: Iterable[Match], cfg: Config) -> dict[str, list[float]]:
    """Each player's overall doubles rating after each of their matches that counted in it."""
    engine = RatingEngine(cfg)
    found: defaultdict[str, list[float]] = defaultdict(list)
    for match in sorted(ledger, key=ledger_order):
        players = match.team_a + match.team_b
        for player in players:
            if player not in engine.players:
                engine.add_player(Player(id=player))
        if not engine.record(match).counted:
            continue
        for player in players:
            state = engine.players[player].ratings.get(RatingFormat.DOUBLES)
            # A singles match leaves the number of matches behind this rating as it was.
            if state is not None and state.matches_played > len(found[player]):
                found[player].append(state.rating)
    return {player: ratings for player, ratings in found.items() if ratings}


def settling_of(paths: Mapping[str, Sequence[float]]) -> Settling | None:
    """The summary of trajectories, or None when fewer than 20 players have 30 matches."""
    distances = []
    for ratings in paths.values():
        if len(ratings) >= SETTLE_MIN_MATCHES:
            level = math.fsum(ratings[-SETTLE_LAST:]) / SETTLE_LAST
            distances.append([abs(rating - level) for rating in ratings])
    if len(distances) < MIN_MEMBERS:
        return None
    checkpoints = []
    for after in SETTLE_CHECKPOINTS:
        reached = [one[after - 1] for one in distances]
        summary = quartiles(reached)
        assert summary is not None  # there are enough players
        checkpoints.append(Checkpoint(after, summary))
    settled = [found for one in distances if (found := _settled_after(one)) is not None]
    return Settling(
        players=len(distances),
        checkpoints=tuple(checkpoints),
        matches_to_settle=quartiles(settled),
    )


def _settled_after(distances: Sequence[float]) -> int | None:
    """The match from which on a rating stays near its later level.

    The last matches make up that level, so only the ones before them are judged.
    """
    judged = distances[:-SETTLE_LAST]
    away = [number for number, one in enumerate(judged, start=1) if one > SETTLE_WITHIN]
    first = away[-1] + 1 if away else 1
    return first if first <= len(judged) else None


def weekly_ratings(ledger: Iterable[Match], cfg: Config) -> list[dict[str, Rated]]:
    """The ratings of a replay every seven days, from the first match date.

    As in the first evaluation, the last replay is at most a week after the last match.
    """
    matches = sorted(ledger, key=ledger_order)
    weeks: list[dict[str, Rated]] = []
    if not matches:
        return weeks
    day = matches[0].played_on
    while day <= matches[-1].played_on + _WEEK:
        engine = replay([one for one in matches if one.played_on <= day], cfg=cfg, as_of=day)
        weeks.append(
            {
                name: Rated(state.rating, state.matches_played)
                for name, player in engine.players.items()
                if (state := player.ratings.get(RatingFormat.DOUBLES)) is not None
            }
        )
        day += _WEEK
    return weeks


def stability_of(weeks: Iterable[Mapping[str, Rated]]) -> Stability:
    """Compare each week with the one before, for players with 10 matches before the week."""
    changes: list[float] = []
    movers: set[str] = set()
    correlations: list[float] = []
    for before, after in pairwise(weeks):
        known = [
            name
            for name, one in before.items()
            if one.played >= STABLE_MIN_MATCHES and name in after
        ]
        for name in known:
            if after[name].played > before[name].played:
                changes.append(abs(after[name].rating - before[name].rating))
                movers.add(name)
        ratings = [[week[name].rating for name in known] for week in (before, after)]
        # There is no order to compare when all the ratings of a week are equal.
        if len(known) >= MIN_MEMBERS and all(len(set(one)) > 1 for one in ratings):
            correlations.append(spearman(*ratings))
    return Stability(quartiles(changes, members=len(movers)), quartiles(correlations))
