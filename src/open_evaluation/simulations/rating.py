# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rate a simulated league with the engine, and compare the ratings with true skill.

A true skill is a rating on a side-out scale of 2.9, the scale of Config(). A
rating under other settings is converted to that scale before it is compared.
"""

import statistics
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from open_engine import (
    Config,
    Match,
    MatchResult,
    PlayerSummary,
    RatingEngine,
    RatingFormat,
    RatingState,
    ScoringType,
)

from .league import TRUTH_SCALE, League, night_date


class LiveEngine:
    """The engine in live mode: every match is rated as it comes, and nothing is replayed.

    A subclass can override record to rate matches in another way.
    """

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._engine = RatingEngine(cfg)

    def record(self, match: Match) -> MatchResult:
        return self._engine.record(match)

    def state(self, player: str) -> RatingState | None:
        """The player's doubles state, or None before the first counted match."""
        known = self._engine.players.get(player)
        return None if known is None else known.ratings.get(RatingFormat.DOUBLES)

    def rating(self, player: str) -> float:
        state = self.state(player)
        return self.cfg.default_rating if state is None else state.rating

    def truth_rating(self, player: str) -> float:
        """The rating on the scale of true skill."""
        return to_truth_scale(self.rating(player), self.cfg)

    def played(self, player: str) -> int:
        state = self.state(player)
        return 0 if state is None else state.matches_played

    def reliability(self, player: str, as_of: date) -> float:
        """What the engine shows, with the cap on players without outside contacts."""
        if self.state(player) is None:
            return 0.0
        return self._summary(player, as_of).reliability

    def variety_count(self, player: str, as_of: date) -> int:
        """Different partners plus different opponents in the window that reliability uses."""
        state = self.state(player)
        if state is None:
            return 0
        start = as_of - timedelta(days=self.cfg.diversity_window_days)
        met = [*state.partners.values(), *state.opponents.values()]
        return sum(last_met >= start for last_met in met)

    def established(self, player: str, as_of: date) -> bool:
        if self.state(player) is None:
            return False
        return self._summary(player, as_of).established

    def _summary(self, player: str, as_of: date) -> PlayerSummary:
        return self._engine.player_summary(player, RatingFormat.DOUBLES, as_of=as_of)


@dataclass(frozen=True)
class Variant:
    """Engine settings under a name, and the class that rates with them."""

    name: str
    cfg: Config
    engine: type[LiveEngine] = LiveEngine

    def start(self) -> LiveEngine:
        return self.engine(self.cfg)


V1 = Variant("v1", Config.published("v1"))
DEFAULTS = Variant("Config()", Config())
PUBLISHED = (V1, DEFAULTS)  # the settings and the order of the published gaming scenarios


@dataclass(frozen=True)
class Reading:
    """What the engine says about a player after a night, next to the truth."""

    player: str
    rating: float  # on the scale of true skill
    true_skill: float
    error: float  # positive when rated too high, relative to the active pool
    reliability: float
    matches: int


def side_out_scale(cfg: Config) -> float:
    return cfg.scale_by_scoring[ScoringType.SIDE_OUT]


def to_truth_units(difference: float, cfg: Config) -> float:
    """A rating difference in units of true skill. It does not change under Config()."""
    return difference * (TRUTH_SCALE / side_out_scale(cfg))


def from_truth_units(difference: float, cfg: Config) -> float:
    return difference * (side_out_scale(cfg) / TRUTH_SCALE)


def to_truth_scale(rating: float, cfg: Config) -> float:
    """A rating on the scale of true skill, where the default rating stays in place."""
    moved = rating - cfg.default_rating
    # Added to the rating, so that a rating under Config() keeps its last bit.
    return rating + (to_truth_units(moved, cfg) - moved)


def relative_errors(
    ratings: Mapping[str, float], skill: Mapping[str, float], pool: Iterable[str]
) -> dict[str, float]:
    """Each player's rating above the pool's mean, minus the same for true skill.

    The ratings are on the scale of true skill.
    """
    players = list(pool)
    mean_rating = statistics.fmean(ratings[player] for player in players)
    mean_skill = statistics.fmean(skill[player] for player in players)
    return {
        player: (ratings[player] - mean_rating) - (skill[player] - mean_skill) for player in players
    }


def errors(live: LiveEngine, skill: Mapping[str, float], pool: Iterable[str]) -> dict[str, float]:
    """The relative errors of a pool under an engine as it stands."""
    players = list(pool)
    return relative_errors({p: live.truth_rating(p) for p in players}, skill, players)


def readings_by_night(league: League, variant: Variant) -> Iterator[tuple[Reading, ...]]:
    """The readings of the active players after every night, as of that night's date."""
    live = variant.start()
    for number, (night, active) in enumerate(zip(league.nights, league.active, strict=True)):
        for match in night:
            live.record(match)
        by_player = errors(live, league.skill, active)
        yield tuple(
            Reading(
                player=player,
                rating=live.truth_rating(player),
                true_skill=league.skill[player],
                error=by_player[player],
                reliability=live.reliability(player, night_date(number)),
                matches=live.played(player),
            )
            for player in active
        )
