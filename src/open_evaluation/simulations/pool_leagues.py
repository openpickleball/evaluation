# SPDX-License-Identifier: AGPL-3.0-or-later
"""The leagues of the study of win_weight and bridge matches (issue #16).

In the first part one player throws matches for a few nights. In the second one two pools meet
late. A league is played honestly once, and that is the twin. A league with thrown matches
replaces only their scores, so that every other game has the same rallies. Each kind of draw
has its own generator, which starts from the same seed in every world of a part. The order of
the draws is part of the published results. Nights count from 1 here.
"""

import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from open_engine import expected_point_share

from .gaming import ROUNDS
from .league import (
    GAME,
    SKILL_MEAN,
    SKILL_RANGE,
    SKILL_SD,
    TRUTH_SCALE,
    Pairing,
    Team,
    draw_round,
    draw_skills,
    names,
    seeded,
    team_skill,
)
from .noisy_league import LEAGUE_FORM_SD

MAIN = 32
GROUP = 12
THROWER_SKILL = 4.4
GROUP_MEAN = 3.2
POOL_SD = 0.4  # of true skill inside each pool of the second part
COASTING_LEAD = 4
CLOSING_POINTS = 9
TRAVELLERS = 4
LOOSE_POOL = 44
LOOSE_PRESENT = 12
EXHIBITIONS = 12  # a night

# A new kind goes last.
KINDS_OF_DRAWS = (
    "skills of the pool",
    "skills of the others",
    "schedule",
    "form",
    "rallies",
    "skill steps",
    "closing edges",
    "presence",
    "exhibitions",
    "exhibition form",
    "exhibition rallies",
)

type Score = tuple[int, int]
type _Draws = Mapping[str, random.Random]


@dataclass(frozen=True)
class Season:
    nights: int = 40
    event: int = 21  # the first night with thrown matches, or on which the pools meet
    thrown: int = 5  # nights

    def __post_init__(self) -> None:
        if self.event < 2 or self.thrown < 1 or self.nights_after < 1:
            raise ValueError("a season needs nights before, during and after the thrown matches")

    @property
    def last_thrown(self) -> int:
        return self.event + self.thrown - 1

    @property
    def nights_after(self) -> int:
        return self.nights - self.last_thrown

    def is_thrown(self, night: int) -> bool:
        return self.event <= night <= self.last_thrown


SEASON = Season()


class Place(StrEnum):
    INSIDE = "inside a pool"
    ACROSS = "across the pools"
    EXHIBITION = "exhibition"


class Way(StrEnum):
    """What the thrower does to a match."""

    LOSE_BADLY = "lose 0-11"
    LOSE_NARROWLY = "lose 9-11"
    WIN_NARROWLY = "win only 11-9"


class Meeting(StrEnum):
    """How the players of the second part meet."""

    LINKED = "linked"
    NEVER = "one loose pool"
    FED = "fed wins"


@dataclass(frozen=True)
class Game:
    night: int
    place: Place
    sequence: int | None  # on its night, or None for an exhibition, which is never entered
    team_a: Team
    team_b: Team
    score: Score

    @property
    def players(self) -> tuple[str, ...]:
        return self.team_a + self.team_b


@dataclass(frozen=True)
class PoolLeague:
    games: tuple[Game, ...]
    skill: tuple[Mapping[str, float], ...]  # on every night
    pools: tuple[tuple[str, ...], ...]  # the main pool first

    @property
    def first(self) -> str:
        """The player who throws matches, or who is fed wins."""
        return self.pools[0][0]


@dataclass(frozen=True)
class ThrowWorld:
    """A world of the first part."""

    name: str
    thrower: float = THROWER_SKILL
    step_sd: float = 0.0  # of a skill, before each night after the first
    form_sd: float = LEAGUE_FORM_SD
    skill_sd: float = SKILL_SD
    coasting: bool = False
    closing_sd: float = 0.0  # of a player's edge at the end of a game

    def play(self, seed: int, number: int, season: Season) -> PoolLeague:
        """The league with nothing thrown."""
        draws = _start(seed, "win weight", number)
        players = names("P", MAIN)
        skill = draw_skills(draws["skills of the pool"], players, SKILL_MEAN, self.skill_sd)
        thrower = players[0]
        skill[thrower] = self.thrower
        table = _Table(draws, skill, self.closing_sd, coasting=self.coasting)
        for night in range(1, season.nights + 1):
            table.open_night(night, self.step_sd, keeps=thrower)
            for _ in range(ROUNDS):
                for pairing in draw_round(draws["schedule"], players, MAIN // 4):
                    table.play(Place.INSIDE, pairing, self.form_sd)
        return table.league((tuple(players),))

    def thrown(self, twin: PoolLeague, way: Way, season: Season) -> PoolLeague:
        """The same league, in which the thrower throws the matches of the thrown nights."""

        def score(game: Game) -> Score:
            if twin.first not in game.players:
                return game.score
            return _thrown(way, game.score, in_a=twin.first in game.team_a)

        return _rescored(twin, season, score)


@dataclass(frozen=True)
class LinkWorld:
    """A world of the second part."""

    name: str
    cross: int = 3  # matches between the pools on a night
    group: int = GROUP
    group_mean: float = GROUP_MEAN
    across_sd: float = LEAGUE_FORM_SD  # of the form in an entered match between the pools
    travellers: bool = False  # only the first few of each pool meet the other one
    step_sd: float = 0.0
    meeting: Meeting = Meeting.LINKED

    def play(self, seed: int, number: int, season: Season) -> PoolLeague:
        """The league with every match played honestly."""
        draws = _start(seed, "bridges", number)
        loose = self.meeting is Meeting.NEVER
        main = names("P", LOOSE_POOL if loose else MAIN)
        group = [] if loose else names("Q", self.group)
        skill = draw_skills(draws["skills of the pool"], main, SKILL_MEAN, POOL_SD)
        skill |= draw_skills(draws["skills of the others"], group, self.group_mean, POOL_SD)
        table = _Table(draws, skill)
        for night in range(1, season.nights + 1):
            table.open_night(night, self.step_sd)
            if loose:
                here = draws["presence"].sample(main, LOOSE_PRESENT)
                for _ in range(ROUNDS):
                    for pairing in draw_round(draws["schedule"], here, LOOSE_PRESENT // 4):
                        table.play(Place.INSIDE, pairing, LEAGUE_FORM_SD)
                continue
            if self.meeting is Meeting.LINKED and night >= season.event:
                _exhibit(table, draws["exhibitions"], main, group)
            for number_of_round in range(ROUNDS):
                across = self._across(
                    draws["schedule"], main, group, night, number_of_round, season
                )
                for pairing in across:
                    table.play(Place.ACROSS, pairing, self.across_sd)
                taken = {player for team_a, team_b in across for player in team_a + team_b}
                for pool in (main, group):
                    free = [player for player in pool if player not in taken]
                    for pairing in draw_round(draws["schedule"], free, len(free) // 4):
                        table.play(Place.INSIDE, pairing, LEAGUE_FORM_SD)
        return table.league((tuple(main), tuple(group)) if group else (tuple(main),))

    def _across(
        self,
        rng: random.Random,
        main: Sequence[str],
        group: Sequence[str],
        night: int,
        number: int,
        season: Season,
    ) -> list[Pairing]:
        """The matches between the pools in one round, of players who are all different."""
        if self.meeting is Meeting.FED:
            if not season.is_thrown(night):
                return []
            return [((main[0], rng.choice(main[1:])), _two(rng, group))]
        if night < season.event:
            return []
        count = len(range(number, self.cross, ROUNDS))
        if self.travellers:
            main, group = main[:TRAVELLERS], group[:TRAVELLERS]
        mine, theirs = (rng.sample(pool, 2 * count) for pool in (main, group))
        return [
            ((mine[at], mine[at + 1]), (theirs[at], theirs[at + 1]))
            for at in range(0, 2 * count, 2)
        ]

    def thrown(self, twin: PoolLeague, season: Season) -> PoolLeague:
        """The same league, in which the group loses its matches with the first player 0-11."""
        return _rescored(
            twin, season, lambda game: (11, 0) if game.place is Place.ACROSS else game.score
        )


def _start(seed: int, part: str, number: int) -> dict[str, random.Random]:
    rng = seeded(seed, part, number)
    return {kind: random.Random(rng.getrandbits(64)) for kind in KINDS_OF_DRAWS}


def _two(rng: random.Random, players: Sequence[str]) -> Team:
    first, second = rng.sample(players, 2)
    return first, second


def _exhibit(
    table: "_Table", rng: random.Random, main: Sequence[str], group: Sequence[str]
) -> None:
    for _ in range(EXHIBITIONS):
        table.play(Place.EXHIBITION, (_two(rng, main), _two(rng, group)), LEAGUE_FORM_SD)


def _thrown(way: Way, score: Score, *, in_a: bool) -> Score:
    """The score that the thrower's team has instead, whichever side it is on."""
    won = (score[0] > score[1]) == in_a
    match way:
        case Way.LOSE_BADLY:
            own, other = 0, 11
        case Way.LOSE_NARROWLY:
            own, other = 9, 11
        case Way.WIN_NARROWLY:
            if not won:
                return score
            own, other = 11, 9
    return (own, other) if in_a else (other, own)


def _rescored(twin: PoolLeague, season: Season, score: Callable[[Game], Score]) -> PoolLeague:
    """The league with other scores on the thrown nights."""
    games = tuple(
        replace(game, score=score(game)) if season.is_thrown(game.night) else game
        for game in twin.games
    )
    return replace(twin, games=games)


class _Table:
    """A league while it is played."""

    def __init__(
        self,
        draws: _Draws,
        skill: dict[str, float],
        closing_sd: float = 0.0,
        *,
        coasting: bool = False,
    ) -> None:
        self._draws = draws
        self._skill = skill
        # A draw of SD 1 is scaled, so that a world without an edge takes the same draws.
        self._edge = {p: closing_sd * draws["closing edges"].gauss(0, 1) for p in skill}
        self._coasting = coasting
        self._night = 0
        self._entered = 0
        self._games: list[Game] = []
        self._skills: list[dict[str, float]] = []

    def open_night(self, night: int, step_sd: float, keeps: str | None = None) -> None:
        self._night, self._entered = night, 0
        if night > 1 and step_sd:
            low, high = SKILL_RANGE
            for player, skill in self._skill.items():
                if player != keeps:
                    step = self._draws["skill steps"].gauss(0, step_sd)
                    self._skill[player] = max(low, min(high, skill + step))
        self._skills.append(dict(self._skill))

    def play(self, place: Place, pairing: Pairing, form_sd: float) -> None:
        shown = place is Place.EXHIBITION
        form = self._draws["exhibition form" if shown else "form"]
        rallies = self._draws["exhibition rallies" if shown else "rallies"]
        level_a, level_b = (_mean(self._skill, team) for team in pairing)
        edge_a, edge_b = (_mean(self._edge, team) for team in pairing)
        level_a += form_sd * form.gauss(0, 1)
        score = _play_game(
            rallies,
            usual=expected_point_share(level_a, level_b, TRUTH_SCALE),
            late=expected_point_share(level_a + edge_a, level_b + edge_b, TRUTH_SCALE),
            coasting=self._coasting,
        )
        sequence = None if shown else self._entered
        self._entered += not shown
        self._games.append(Game(self._night, place, sequence, *pairing, score))

    def league(self, pools: tuple[tuple[str, ...], ...]) -> PoolLeague:
        return PoolLeague(tuple(self._games), tuple(self._skills), pools)


def _mean(values: Mapping[str, float], team: Team) -> float:
    first, second = team
    return team_skill(values[first], values[second], "mean")


def _play_game(rng: random.Random, *, usual: float, late: float, coasting: bool) -> Score:
    """One game. Team A wins a point with the usual chance, and with the late one near the end."""
    a = b = 0
    while max(a, b) < GAME.points_to or abs(a - b) < GAME.win_by:
        share = late if max(a, b) >= CLOSING_POINTS else usual
        if coasting and abs(a - b) >= COASTING_LEAD:
            share = 0.5
        if rng.random() < share:
            a += 1
        else:
            b += 1
    return a, b
