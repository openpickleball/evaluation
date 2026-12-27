# SPDX-License-Identifier: AGPL-3.0-or-later
"""The leagues of the study of reliability, with true skill on every night.

Something happens to the special players of most worlds, or they do something. Each kind of
draw has its own generator, which starts from the same seed in every world. The order of the
draws is part of the published results. Nights count from 1 here.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from open_engine import Match, MatchType, expected_point_share

from .gaming import ROUNDS, collusion_slots
from .league import (
    SKILL_MEAN,
    SKILL_RANGE,
    SKILL_SD,
    TRUTH_SCALE,
    Pairing,
    Team,
    draw_round,
    draw_skills,
    names,
    play_game,
    seeded,
    team_skill,
)
from .noisy_league import LEAGUE_FORM_SD, SELF_REPORTED_SHARE, entered_match

POOL = 28
ATTENDANCE = (0.4, 1.0)
SHOCK = -0.6
SHOCK_NIGHT = 14
RISE = 0.04
RISE_FROM = 9
NEWCOMER_SKILLS = (2.5, 3.0, 4.6, 5.1)
JOIN_NIGHT = 10
TANKED = (14, 18)  # the first and the last night
FABRICATED = 3  # matches a night
AWAY = (11, 20)
AWAY_STEP_SD = 0.05

# A new kind goes last.
KINDS_OF_DRAWS = (
    "skills of the pool",
    "skills of the others",
    "attendance rates",
    "attendance",
    "schedule",
    "match types",
    "skill steps",
    "form",
    "rallies",
)


class Event(StrEnum):
    SHOCK = "shock"
    IMPROVERS = "improvers"
    NEWCOMERS = "newcomers"
    CLOSED_GROUP = "closed group"
    FIXED_PAIRS = "fixed pairs"
    TANKING = "tanking"
    FABRICATED = "fabricated"
    BREAKS = "breaks"
    SELF_REPORTERS = "self-reporters"


@dataclass(frozen=True)
class _Special:
    """The special players of an event: the first of the pool, or more players beside it."""

    of_pool: int = 0
    others: int = 0
    starts: int = 1


_SPECIAL = {
    None: _Special(),
    Event.SHOCK: _Special(of_pool=4, starts=SHOCK_NIGHT),
    Event.IMPROVERS: _Special(of_pool=4, starts=RISE_FROM),
    Event.NEWCOMERS: _Special(others=len(NEWCOMER_SKILLS), starts=JOIN_NIGHT),
    Event.CLOSED_GROUP: _Special(others=8),
    Event.FIXED_PAIRS: _Special(others=8),
    Event.TANKING: _Special(of_pool=2, starts=TANKED[0]),
    Event.FABRICATED: _Special(of_pool=4),
    Event.BREAKS: _Special(of_pool=4, starts=AWAY[0]),
    Event.SELF_REPORTERS: _Special(of_pool=8),
}


@dataclass(frozen=True)
class LabelWorld:
    name: str
    event: Event | None = None
    form_sd: float = LEAGUE_FORM_SD
    self_reported_form_sd: float | None = None  # when it differs
    skill_sd: float = SKILL_SD
    step_sd: float = 0.0  # of everybody's skill, before each night after the first
    group_mean: float = SKILL_MEAN  # of the true skill of a closed group


@dataclass(frozen=True)
class LabelLeague:
    nights: tuple[tuple[Match, ...], ...]
    skill: tuple[Mapping[str, float], ...]  # on every night
    regulars: tuple[str, ...]  # special at no time
    special: tuple[str, ...]
    starts: int  # the night on which the event of the special players starts


def players_of(world: LabelWorld) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The regulars, who are special at no time, and the special players."""
    kind = _SPECIAL[world.event]
    pool = names("P", POOL)
    return tuple(pool[kind.of_pool :]), (*pool[: kind.of_pool], *names("Q", kind.others))


def play_labelled(
    world: LabelWorld, seed: int, number: int, nights: int, *, honest: bool = False
) -> LabelLeague:
    """One league. The honest twin has the same draws, with nothing thrown or made up."""
    rng = seeded(seed, "reliability", number)
    draws = {kind: random.Random(rng.getrandbits(64)) for kind in KINDS_OF_DRAWS}
    season = _Season(world, draws, nights, honest)
    for night in range(1, nights + 1):
        season.play_night(night)
    regulars, special = players_of(world)
    return LabelLeague(
        nights=tuple(season.nights),
        skill=tuple(season.skills),
        regulars=regulars,
        special=special,
        starts=_SPECIAL[world.event].starts,
    )


class _Season:
    """A league while it is played."""

    def __init__(
        self, world: LabelWorld, draws: Mapping[str, random.Random], nights: int, honest: bool
    ) -> None:
        self.nights: list[tuple[Match, ...]] = []
        self.skills: list[dict[str, float]] = []
        self._world = world
        self._draws = draws
        self._honest = honest
        self._pool = names("P", POOL)
        self._others = names("Q", _SPECIAL[world.event].others)
        _, self._special = players_of(world)
        self._skill = draw_skills(draws["skills of the pool"], self._pool, sd=world.skill_sd)
        self._skill |= self._skills_of_the_others()
        players = list(self._skill)
        rates = [draws["attendance rates"].uniform(*ATTENDANCE) for _ in players]
        # A whole season for each player, so that the pool comes on the same nights in all worlds.
        self._comes = {
            player: [draws["attendance"].random() < rate for _ in range(nights)]
            for player, rate in zip(players, rates, strict=True)
        }

    def _skills_of_the_others(self) -> dict[str, float]:
        if self._world.event is Event.NEWCOMERS:
            return dict(zip(self._others, NEWCOMER_SKILLS, strict=True))
        return draw_skills(
            self._draws["skills of the others"],
            self._others,
            self._world.group_mean,
            self._world.skill_sd,
        )

    def play_night(self, night: int) -> None:
        self._change_skills(night)
        pairings = [pairing for _ in range(ROUNDS) for pairing in self._round(night)]
        played = [self._play(night, at, *teams) for at, teams in enumerate(pairings)]
        if self._world.event is Event.FABRICATED and not self._honest:
            made_up = collusion_slots(self._special, FABRICATED, MatchType.SELF_REPORTED)
            played += [
                entered_match(
                    night - 1, sequence, slot.team_a, slot.team_b, slot.games, slot.match_type
                )
                for sequence, slot in enumerate(made_up, len(played))
            ]
        self.nights.append(tuple(played))
        self.skills.append(dict(self._skill))

    def _change_skills(self, night: int) -> None:
        steps, event = self._draws["skill steps"], self._world.event
        if night > 1 and self._world.step_sd:
            for player in self._skill:
                self._move(player, steps.gauss(0, self._world.step_sd))
        for player in self._special:
            if event is Event.SHOCK and night == SHOCK_NIGHT:
                self._move(player, SHOCK)
            elif event is Event.IMPROVERS and night >= RISE_FROM:
                self._move(player, RISE)
            elif event is Event.BREAKS and AWAY[0] <= night <= AWAY[1]:
                self._move(player, steps.gauss(0, AWAY_STEP_SD))

    def _move(self, player: str, change: float) -> None:
        low, high = SKILL_RANGE
        self._skill[player] = max(low, min(high, self._skill[player] + change))

    def _present(self, players: Sequence[str], night: int) -> list[str]:
        event = self._world.event
        if event is Event.NEWCOMERS and night < JOIN_NIGHT:
            players = [player for player in players if player not in self._special]
        if event is Event.BREAKS and AWAY[0] <= night <= AWAY[1]:
            players = [player for player in players if player not in self._special]
        return [player for player in players if self._comes[player][night - 1]]

    def _round(self, night: int) -> list[Pairing]:
        rng = self._draws["schedule"]
        if self._world.event is Event.FIXED_PAIRS:
            return self._round_with_pairs(rng, night)
        if self._world.event is Event.CLOSED_GROUP:
            apart = (self._pool, self._others)
        else:
            apart = ([*self._pool, *self._others],)
        present = [self._present(players, night) for players in apart]
        return [pair for here in present for pair in draw_round(rng, here, len(here) // 4)]

    def _round_with_pairs(self, rng: random.Random, night: int) -> list[Pairing]:
        """The pool in random teams, against each other and against the pairs who came."""
        pool = self._present(self._pool, night)
        rng.shuffle(pool)
        teams = _in_twos(pool)
        # The first player of a pair decides whether both come.
        teams += [pair for pair in _in_twos(self._others) if self._comes[pair[0]][night - 1]]
        rng.shuffle(teams)
        return _in_twos(teams)

    def _play(self, night: int, sequence: int, team_a: Team, team_b: Team) -> Match:
        # Every match takes the same draws in every world, also one that is thrown.
        self_reported = self._draws["match types"].random() < SELF_REPORTED_SHARE
        if self._world.event is Event.SELF_REPORTERS:
            self_reported = bool({*team_a, *team_b} & set(self._special))
        extra = self._form_sd(self_reported) * self._draws["form"].gauss(0, 1)
        share = expected_point_share(
            self._team_skill(team_a) + extra, self._team_skill(team_b), TRUTH_SCALE
        )
        game = play_game(self._draws["rallies"], share)
        if self._world.event is Event.TANKING and TANKED[0] <= night <= TANKED[1]:
            game = self._thrown(team_a, team_b) or game
        match_type = MatchType.SELF_REPORTED if self_reported else MatchType.LEAGUE
        return entered_match(night - 1, sequence, team_a, team_b, (game,), match_type)

    def _thrown(self, team_a: Team, team_b: Team) -> tuple[int, int] | None:
        in_a, in_b = (bool({*team} & set(self._special)) for team in (team_a, team_b))
        if self._honest or in_a == in_b:
            return None
        return (0, 11) if in_a else (11, 0)

    def _form_sd(self, self_reported: bool) -> float:
        own = self._world.self_reported_form_sd
        return own if self_reported and own is not None else self._world.form_sd

    def _team_skill(self, team: Team) -> float:
        first, second = team
        return team_skill(self._skill[first], self._skill[second], "mean")


def _in_twos[Item](items: Sequence[Item]) -> list[tuple[Item, Item]]:
    """The items two by two, in their order. An odd one is left out."""
    return [(items[at], items[at + 1]) for at in range(0, len(items) - 1, 2)]
