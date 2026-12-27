# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bridge rule: which matches look as if they tie two pools together.

It reads only what the engine has stored before a match, the players of the match and its date.
It never reads the score, or who belongs to which pool. The control for it gives the same extra
weight to other matches, and does use the true pools, because nobody proposes it.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date, timedelta
from enum import StrEnum
from fractions import Fraction

from open_engine import Config, MatchResult, MatchType, RatingFormat, RatingState

from .league import Team, night_date
from .noisy_league import entered_match
from .pool_leagues import Game, Place
from .rating import LiveEngine

LEAST_MATCHES = 5  # of each player, before their contacts say anything
LEAST_OVERLAP = Fraction(1, 2)  # of a match that is no bridge

USUAL_TYPE = MatchType.LEAGUE
# The engine takes a weight only by type, and treats all verified types alike otherwise.
EXTRA_TYPE = MatchType.TOURNAMENT


class Extra(StrEnum):
    """The matches that get the extra weight of a setting."""

    NONE = "none"
    RULE = "bridges"
    CONTROL = "elsewhere"
    TRUE = "true cross-pool matches"


def _contacts(state: RatingState, since: date, without: Collection[str]) -> set[str]:
    """Everybody whom the player has met since that day, as the engine's window has it."""
    return {
        other
        for met in (state.partners, state.opponents)
        for other, last_met in met.items()
        if last_met >= since and other not in without
    }


def _overlap(one: set[str], other: set[str]) -> Fraction:
    """The shared contacts, as a share of the smaller number. Nobody left shows no other pool."""
    smaller = min(len(one), len(other))
    return Fraction(len(one & other), smaller) if smaller else Fraction(1)


def is_bridge(
    states: Mapping[str, RatingState | None],
    team_a: Team,
    team_b: Team,
    on: date,
    window_days: int,
) -> bool:
    """Whether opponents share few contacts, from the states before the match."""
    players = (*team_a, *team_b)
    since = on - timedelta(days=window_days)
    contacts = {}
    for player in players:
        state = states[player]
        if state is None or state.matches_played < LEAST_MATCHES:
            return False
        contacts[player] = _contacts(state, since, players)
    overlaps = [_overlap(contacts[one], contacts[other]) for one in team_a for other in team_b]
    return sum(overlaps) / len(overlaps) < LEAST_OVERLAP


class PoolEngine(LiveEngine):
    """The engine in live mode, for the matches of these leagues."""

    def share(self, game: Game) -> float:
        """The share of the points that the engine expects of team A."""
        return self._engine.predict_point_share(game.team_a, game.team_b, RatingFormat.DOUBLES)

    def flags(self, game: Game) -> bool:
        """The bridge rule, for a match that the engine has not heard of yet."""
        states = {player: self.state(player) for player in game.players}
        return is_bridge(
            states,
            game.team_a,
            game.team_b,
            night_date(game.night - 1),
            self.cfg.diversity_window_days,
        )

    def enter(self, game: Game, *, extra: bool = False) -> MatchResult:
        if game.sequence is None:
            raise ValueError("an exhibition is never entered")
        match_type = EXTRA_TYPE if extra else USUAL_TYPE
        return self.record(
            entered_match(
                game.night - 1, game.sequence, game.team_a, game.team_b, (game.score,), match_type
            )
        )

    def connected(self, players: Iterable[str], night: int) -> list[bool]:
        """What the engine says about each player after a night."""
        day = night_date(night - 1)
        return [
            self.state(player) is not None and self._summary(player, day).connectivity.connected
            for player in players
        ]


def flag_bridges(games: Iterable[Game], cfg: Config) -> tuple[bool, ...]:
    """The rule for every game. An exhibition is never flagged.

    The contacts of the players depend on no weight and no score, so the flags are the same
    under every setting.
    """
    live = PoolEngine(cfg)
    found = []
    for game in games:
        if game.sequence is None:
            found.append(False)
            continue
        found.append(live.flags(game))
        live.enter(game)
    return tuple(found)


def spread_extra(
    extra: Extra, games: Sequence[Game], flags: Sequence[bool]
) -> tuple[tuple[bool, ...], int]:
    """Which games get the extra weight, and how many bridges the control never paid back."""
    match extra:
        case Extra.NONE:
            return (False,) * len(games), 0
        case Extra.RULE:
            return tuple(flags), 0
        case Extra.TRUE:
            return tuple(game.place is Place.ACROSS for game in games), 0
        case Extra.CONTROL:
            return _paid_back(games, flags)


def _paid_back(games: Sequence[Game], flags: Sequence[bool]) -> tuple[tuple[bool, ...], int]:
    owed = 0
    given = []
    for game, flagged in zip(games, flags, strict=True):
        pays = not flagged and game.place is Place.INSIDE and owed > 0
        owed += flagged - pays
        given.append(pays)
    return tuple(given), owed
