# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simulated leagues in which the weight of the weaker player of a team is known.

The strength of a team is w * weaker + (1 - w) * stronger, from the true skills of its players. A
league is played once, until it has enough matches that can be scored, and is then read at several
sizes. The order of the random draws is part of the published results.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from open_engine import Match, MatchType, expected_point_share

from ..eligibility import eligible
from .league import (
    SKILL_MEAN,
    START,
    TRUTH_SCALE,
    Pairing,
    Team,
    draw_round,
    names,
    pair_up,
    play_game,
    seeded,
)
from .noisy_league import LEAGUE_FORM_SD, entered_match
from .rating import V1

BASE = V1
# The true weights under the names that the seeds, the tables and the files use.
TRUE_WEIGHTS: Mapping[str, float] = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}
ROUNDS = 4  # a night, one more than in the other studies
SKILL_SD = 0.6
SKILL_RANGE = (2.0, 6.0)
# True skill of `skewed skills`: this, plus a gamma draw.
SKEWED_START = 3.0
SKEWED_SHAPE = 2.0
SKEWED_SCALE = 0.4
PAIR_STAYS = 0.9  # the chance that a pair plays together in a round

type Line = tuple[tuple[float, float], tuple[float, float]]
# The two ends of a straight line. Beyond an end the value stays as it is there.
UNEVEN_FORM: Line = ((3.0, 1.2), (4.6, 0.4))  # the SD of a player's form, by true skill
# What the difference of two strengths is multiplied by, by the mean true skill of the four.
COMPRESSION: Line = ((3.4, 0.5), (4.2, 1.0))

# Each kind of draw has its own generator. A new kind goes last.
_KINDS = ("skills", "schedule", "form", "rallies", "steps")


@dataclass(frozen=True)
class WeightWorld:
    """What a league is like. The defaults are those of the first world of the study."""

    name: str
    players: int = 120
    courts: int = 10
    skill_sd: float = SKILL_SD
    pairs: int = 0  # teams that stay together in most rounds
    skewed: bool = False  # many weaker players and a long tail of strong ones
    step_sd: float = 0.0  # of the change of a skill between two nights
    uneven: bool = False  # the form is each player's own, and varies more for a weaker one
    compressed: bool = False  # skills count for less where the four players are weaker


WORLDS = (
    WeightWorld("random partners, wide skills"),
    WeightWorld("random partners, narrow skills", skill_sd=0.3),
    WeightWorld("mostly fixed partners", pairs=48),
    WeightWorld("skewed skills", skewed=True),
    WeightWorld("changing skill", step_sd=0.03),
    WeightWorld("uneven noise", uneven=True),
    WeightWorld("compressed weak end", compressed=True),
)


@dataclass(frozen=True)
class Grown:
    """The ledger of a league when it had grown to a size."""

    matches: tuple[Match, ...]
    skill: Mapping[str, float]  # on the night of the last match


def seed_of(seed: int, world: str, weight: str, number: int) -> random.Random:
    """The generator of one league. No two leagues of the study share one."""
    return seeded(seed, f"team weight, {world}, {weight}", number)


def night_day(night: int) -> date:
    """Two nights a week, on Monday and on Thursday."""
    weeks, second = divmod(night, 2)
    return START + timedelta(weeks=weeks, days=3 * second)


def form_sd(skill: float) -> float:
    """How much the form of a player varies in `uneven noise`."""
    return _on(UNEVEN_FORM, skill)


def skill_factor(level: float) -> float:
    """How much of a difference in strength counts in `compressed weak end`."""
    return _on(COMPRESSION, level)


def _on(line: Line, at: float) -> float:
    (low, first), (high, last) = line
    share = min(1.0, max(0.0, (at - low) / (high - low)))
    return first + share * (last - first)


def grow(
    rng: random.Random, world: WeightWorld, weight: float, sizes: Sequence[int]
) -> tuple[Grown, ...]:
    """One league at each size, which counts the matches that can be scored."""
    season = _Season(rng, world, weight)
    while (missing := max(sizes) - len(scored := eligible(season.matches, BASE.cfg))) > 0:
        # A night adds at most as many as it has matches, so this never plays a night too many.
        for _ in range(-(-missing // (ROUNDS * world.courts))):
            season.play_night()
    place = {match.match_id: at for at, match in enumerate(season.matches)}
    ends = [place[scored[size - 1].match_id] for size in sizes]
    return tuple(
        Grown(tuple(season.matches[: end + 1]), season.skills[season.nights[end]]) for end in ends
    )


class _Season:
    """A league while it is played."""

    def __init__(self, rng: random.Random, world: WeightWorld, weight: float) -> None:
        self.matches: list[Match] = []
        self.nights: list[int] = []  # of each match
        self.skills: list[dict[str, float]] = []  # on each night
        self._rng = {kind: random.Random(rng.getrandbits(64)) for kind in _KINDS}
        self._world = world
        self._weight = weight
        self._players = names("P", world.players, 3)
        self._skill = {player: _within(self._draw_skill()) for player in self._players}
        self._pairs: list[Team] = []
        self._loose: list[str] = []
        if world.pairs:
            mixed = self._rng["schedule"].sample(self._players, world.players)
            self._pairs = _teams(mixed[: 2 * world.pairs])
            self._loose = mixed[2 * world.pairs :]

    def _draw_skill(self) -> float:
        rng = self._rng["skills"]
        if self._world.skewed:
            return SKEWED_START + rng.gammavariate(SKEWED_SHAPE, SKEWED_SCALE)
        return rng.gauss(SKILL_MEAN, self._world.skill_sd)

    def play_night(self) -> None:
        night = len(self.skills)
        if night and self._world.step_sd:
            for player, skill in self._skill.items():
                step = self._rng["steps"].gauss(0, self._world.step_sd)
                self._skill[player] = _within(skill + step)
        self.skills.append(dict(self._skill))
        pairings = [pairing for _ in range(ROUNDS) for pairing in self._round()]
        for sequence, (team_a, team_b) in enumerate(pairings):
            edge = self._difference(team_a, team_b) + self._form(team_a, team_b)
            games = (play_game(self._rng["rallies"], expected_point_share(edge, 0, TRUTH_SCALE)),)
            match = entered_match(night, sequence, team_a, team_b, games, MatchType.LEAGUE)
            # The helper has one night a week.
            self.matches.append(replace(match, played_on=night_day(night)))
            self.nights.append(night)

    def _round(self) -> list[Pairing]:
        rng, courts = self._rng["schedule"], self._world.courts
        if not self._pairs:
            return draw_round(rng, self._players, courts)
        # Partners who never part have equal ratings, and then the weight changes no prediction.
        stay = [rng.random() < PAIR_STAYS for _ in self._pairs]
        together = [pair for pair, stays in zip(self._pairs, stay, strict=True) if stays]
        split = [pair for pair, stays in zip(self._pairs, stay, strict=True) if not stays]
        loose = self._loose + [player for pair in split for player in pair]
        teams = together + _teams(rng.sample(loose, len(loose)))
        return pair_up([player for team in rng.sample(teams, 2 * courts) for player in team])

    def _difference(self, team_a: Team, team_b: Team) -> float:
        """By how much team A is stronger, as far as it counts in this match."""
        difference = self._strength(team_a) - self._strength(team_b)
        if not self._world.compressed:
            return difference
        # The factor is above 0, so it never changes who is stronger.
        level = sum(self._skill[player] for player in (*team_a, *team_b)) / 4
        return difference * skill_factor(level)

    def _strength(self, team: Team) -> float:
        weaker, stronger = sorted(self._skill[player] for player in team)
        return self._weight * weaker + (1 - self._weight) * stronger

    def _form(self, team_a: Team, team_b: Team) -> float:
        """What is added to the difference of the two teams in one match."""
        rng = self._rng["form"]
        if not self._world.uneven:
            return rng.gauss(0, LEAGUE_FORM_SD)
        of_a, of_b = (
            sum(rng.gauss(0, form_sd(self._skill[player])) for player in team) / 2
            for team in (team_a, team_b)
        )
        return of_a - of_b


def _teams(players: Sequence[str]) -> list[Team]:
    return [(players[at], players[at + 1]) for at in range(0, len(players), 2)]


def _within(skill: float) -> float:
    low, high = SKILL_RANGE
    return max(low, min(high, skill))
