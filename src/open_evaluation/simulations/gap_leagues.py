# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simulated leagues whose players estimate their own rating, with a known share at a gap of 1.

A point is the true gap of one point, so the cell fixes the chance of winning a point there. The
engine rates a league while it is played, because the courts of some cells follow the ratings. A
league is played once, until it has enough usable matches, and is then read at several sizes. The
order of the random draws is part of the published results.
"""

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from statistics import NormalDist

from open_engine import Match, MatchType

from ..rating_gap import share_at, usable_matches
from .league import GAME, SKILL_MEAN, Pairing, names, pair_up, play_game, seeded
from .noisy_league import entered_match
from .rating import V1

BASE = V1
ROUNDS = 3  # a night
GROUPS = 3
LEVEL_SD = 0.6
GIVING = 0.6  # the chance that a player gives an estimate
ESTIMATE_SD = 0.6  # of the error of an estimate
ESTIMATE_RANGE = (2.0, 8.0)
PLACING_SD = 0.3  # of the error with which an organizer sees a true level
HALF = 0.5  # the chance of a round by own estimates in the cell with half of them
UNDERSTATED = 0.8  # what is left of the distance from the average
FORM_SD = 0.5  # in log-odds
STEP_SD = 0.02  # of the change of a level between two nights

# Each kind of draw has its own generator. A new kind goes last.
_KINDS = ("levels", "estimates", "schedule", "courts", "form", "rallies", "steps")
_PARTS = 2000  # of the numerical integration, over this many SDs on each side
_REACH = 8


class Courts(StrEnum):
    """Who plays on a court together."""

    MIXED = "mixed"
    LEVEL = "three groups by level"
    RATING = "three groups by rating"
    STRICT = "strict"
    OWN = "three groups by own estimate"
    HALF_OWN = "half of the rounds by own estimate"


@dataclass(frozen=True)
class GapCell:
    """One kind of league. Only a test changes the number of players."""

    courts: Courts
    against: int  # points of the weaker team at a true gap of one point, when the other has 11
    habit: str = ""  # what else is true, for the name
    stretch: float = 1.0  # what an estimate keeps of the distance from the average
    form_sd: float = 0.0
    step_sd: float = 0.0
    players: int = 800
    present: int = 120  # a night

    def __post_init__(self) -> None:
        if self.present % (4 * GROUPS):
            raise ValueError("every group has to fill its courts")

    @property
    def result(self) -> str:
        return f"{GAME.points_to}-{self.against}"

    @property
    def name(self) -> str:
        """The name that the seeds, the tables and the files use."""
        return ", ".join(part for part in (self.courts, self.result, self.habit) if part)

    @property
    def log_odds(self) -> float:
        """Of a point at a true gap of one point, without form."""
        return math.log(GAME.points_to / self.against)

    @property
    def true_share(self) -> float:
        """The mean chance of a point at a true gap of one point."""
        if not self.form_sd:
            return share_at(self.log_odds)
        normal, width = NormalDist(), 2 * _REACH / _PARTS
        middles = [-_REACH + (part + 0.5) * width for part in range(_PARTS)]
        return math.fsum(
            normal.pdf(at) * width * share_at(self.log_odds + self.form_sd * at) for at in middles
        )


RESULTS = (3, 4, 5)
_TWO = (Courts.MIXED, Courts.LEVEL)
CELLS = (
    *(
        GapCell(courts, against)
        for courts in (Courts.MIXED, Courts.LEVEL, Courts.RATING, Courts.STRICT)
        for against in RESULTS
    ),
    GapCell(Courts.OWN, 4),
    GapCell(Courts.HALF_OWN, 4),
    *(GapCell(courts, 4, "understated", stretch=UNDERSTATED) for courts in _TWO),
    *(GapCell(courts, 4, "form", form_sd=FORM_SD) for courts in _TWO),
    *(GapCell(courts, 4, "changing level", step_sd=STEP_SD) for courts in _TWO),
)


@dataclass(frozen=True)
class GapLeague:
    """A league at each size, with what the calculation needs to know."""

    sizes: tuple[tuple[Match, ...], ...]
    estimates: Mapping[str, float]
    before: Mapping[str, tuple[float, ...]]  # the four ratings just before each match


def seed_of(seed: int, cell: str, number: int) -> random.Random:
    """The generator of one league. No two leagues of the study share one."""
    return seeded(seed, f"rating gap, {cell}", number)


def grow(rng: random.Random, cell: GapCell, sizes: Sequence[int]) -> GapLeague:
    """One league at each size, which counts the usable matches."""
    season = _Season(rng, cell)
    a_night = ROUNDS * cell.present // 4
    while True:
        usable = usable_matches(season.matches, BASE.cfg, season.estimates, season.before)
        missing = max(sizes) - len(usable)
        if missing <= 0:
            break
        # A night adds at most as many as it has matches, so this never plays a night too many.
        for _ in range(-(-missing // a_night)):
            season.play_night()
    place = {match.match_id: at for at, match in enumerate(season.matches)}
    ends = [place[usable[size - 1].match_id] + 1 for size in sizes]
    return GapLeague(
        tuple(tuple(season.matches[:end]) for end in ends), season.estimates, season.before
    )


class _Season:
    """A league while it is played."""

    def __init__(self, rng: random.Random, cell: GapCell) -> None:
        self.matches: list[Match] = []
        self.before: dict[str, tuple[float, ...]] = {}
        self._rng = {kind: random.Random(rng.getrandbits(64)) for kind in _KINDS}
        self._cell = cell
        self._players = names("P", cell.players, 3)
        levels, estimates = self._rng["levels"], self._rng["estimates"]
        self._level = {player: levels.gauss(SKILL_MEAN, LEVEL_SD) for player in self._players}
        self.estimates = {
            player: self._guess(estimates, player)
            for player in self._players
            if estimates.random() < GIVING
        }
        self._live = BASE.start()
        self._night = 0

    def _guess(self, rng: random.Random, player: str) -> float:
        """What a player thinks their level is."""
        low, high = ESTIMATE_RANGE
        seen = SKILL_MEAN + self._cell.stretch * (self._level[player] - SKILL_MEAN)
        return round(max(low, min(high, seen + rng.gauss(0, ESTIMATE_SD))), 2)

    def play_night(self) -> None:
        if self._night and self._cell.step_sd:
            for player in self._players:
                self._level[player] += self._rng["steps"].gauss(0, self._cell.step_sd)
        present = self._rng["schedule"].sample(self._players, self._cell.present)
        sequence = 0
        for _ in range(ROUNDS):
            for team_a, team_b in self._round(present):
                chance = share_at(self._edge((*team_a, *team_b)))
                games = (play_game(self._rng["rallies"], chance),)
                match = entered_match(
                    self._night, sequence, team_a, team_b, games, MatchType.LEAGUE
                )
                self._record(match)
                sequence += 1
        self._night += 1

    def _record(self, match: Match) -> None:
        ratings = tuple(self._live.rating(player) for player in (*match.team_a, *match.team_b))
        self.matches.append(match)
        if self._live.record(match).counted:
            self.before[match.match_id] = ratings

    def _edge(self, four: Sequence[str]) -> float:
        """The log-odds that team A wins a point."""
        a, b, c, d = (self._level[player] for player in four)
        edge = self._cell.log_odds * (a + b - c - d) / 2
        if self._cell.form_sd:
            edge += self._rng["form"].gauss(0, self._cell.form_sd)
        return edge

    def _round(self, present: Sequence[str]) -> list[Pairing]:
        """The players in order of what the courts follow, and at random inside a group."""
        order, size = list(present), len(present)
        if (sees := self._sorted_by()) is not None:
            order.sort(key={player: sees(player) for player in present}.__getitem__)
            size = 4 if self._cell.courts is Courts.STRICT else len(present) // GROUPS
        mixed = [
            player
            for at in range(0, len(order), size)
            for player in self._rng["schedule"].sample(order[at : at + size], size)
        ]
        return pair_up(mixed)

    def _sorted_by(self) -> Callable[[str], float] | None:
        """What this round's courts follow, or None for mixed ones. Errors are new in a round."""
        rng = self._rng["courts"]
        match self._cell.courts:
            case Courts.LEVEL | Courts.STRICT:
                return lambda player: self._level[player] + rng.gauss(0, PLACING_SD)
            case Courts.RATING:
                return self._live.rating
            case Courts.HALF_OWN if rng.random() >= HALF:
                return None
            case Courts.OWN | Courts.HALF_OWN:
                return self._own_view
            case _:
                return None

    def _own_view(self, player: str) -> float:
        """The estimate, or a guess with the same error for a player who gave none."""
        if player in self.estimates:
            return self.estimates[player]
        return self._guess(self._rng["courts"], player)
