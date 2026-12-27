# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simulated leagues whose results hold more noise than the points of a game.

A form term is drawn for each match, skill can change, entries can be wrong or missing, and
two teams can have a lasting edge over each other. Each kind of draw has its own generator,
which starts from the same seed under every assumption, so that leagues with the same number
are comparable. The order of the draws is part of the published results.
"""

import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from open_engine import Match, MatchType, RatingFormat, expected_point_share

from .gaming import ROUNDS, collusion_slots
from .league import (
    GAME,
    SKILL_RANGE,
    TRUTH_SCALE,
    Games,
    Pairing,
    Team,
    draw_round,
    draw_skills,
    names,
    night_date,
    pair_up,
    play_game,
    seeded,
    team_skill,
)
from .study import PLAYED, Moment, SimulatedLeague

LEAGUE_FORM_SD = 0.6
SELF_REPORTED_SHARE = 0.75  # of the matches that are not a group's own
SETTLED_MATCHES = 5
JOINT_NIGHTS = 4  # on every fourth night a group joins the outsiders

INSIDE = "inside the group"
OUTSIDERS = "against outsiders"
EVERYONE = "among all players"

# Each kind of draw has its own generator. A new kind goes last.
_KINDS = (
    "schedule",
    "types",
    "steps",
    "submitters",
    "form",
    "rallies",
    "edges",
    "exhibitions",
    "exhibition form",
    "exhibition rallies",
    "wrong scores",
    "roles",
)

type Rounds = Callable[[random.Random, Sequence[str]], list[list[Pairing]]]


def random_doubles(rng: random.Random, players: Sequence[str]) -> list[list[Pairing]]:
    return [draw_round(rng, players, len(players) // 4) for _ in range(ROUNDS)]


def foursome(rng: random.Random, players: Sequence[str]) -> list[list[Pairing]]:
    """Each of the four partners each other one once."""
    one, *others = players
    rounds = []
    for partner in others:
        first, second = (player for player in others if player != partner)
        rounds.append([((one, partner), (first, second))])
    return rounds


def fixed_pairs(rng: random.Random, players: Sequence[str]) -> list[list[Pairing]]:
    """Each of the four pairs meets each other pair once."""
    one, *others = _pairs(players)
    rounds = []
    for opponent in others:
        first, second = (pair for pair in others if pair != opponent)
        rounds.append([(one, opponent), (first, second)])
    return rounds


def _pairs(players: Sequence[str]) -> list[Team]:
    return [(players[at], players[at + 1]) for at in range(0, len(players), 2)]


@dataclass(frozen=True)
class Population:
    """Who plays whom. Without a group, everybody plays random doubles."""

    name: str
    pool: int  # the players outside the group
    group: int = 0
    group_rounds: Rounds = random_doubles
    paired: bool = False  # the group's partners never change among itself
    joins: bool = True  # the group plays the outsiders on some nights
    exhibitions: int = 0  # a night, in each place


@dataclass(frozen=True)
class Assumption:
    """What is wrong with the results of a league. By default only form."""

    name: str
    self_reported_sd: float = LEAGUE_FORM_SD
    step_sd: float = 0.0  # of the change of a skill between two nights
    wrong_share: float = 0.0  # of the self-reported scores, entered for the wrong teams
    winners_only: int = 0  # players who don't enter a match that they lost
    fabricators: int = 0  # players who enter matches that were never played
    edge_sd: float = 0.0  # of a team's lasting edge over another team


class Edges:
    """The lasting edge of one team over another, the same whenever they meet.

    Each comes from the names of the teams, so that it does not matter who meets first.
    """

    def __init__(self, seed: int, sd: float) -> None:
        self._seed = seed
        self._sd = sd
        self._known: dict[tuple[Team, Team], float] = {}

    def between(self, team_a: Team, team_b: Team) -> float:
        if not self._sd:
            return 0.0
        first, second = sorted((_in_order(team_a), _in_order(team_b)))
        if (first, second) not in self._known:
            text = "-".join((*first, *second))
            self._known[first, second] = random.Random(f"{self._seed}-{text}").gauss(0, self._sd)
        edge = self._known[first, second]
        return edge if first == _in_order(team_a) else -edge


def _in_order(team: Team) -> Team:
    first, second = sorted(team)
    return first, second


def play_noisy(
    seed: int,
    number: int,
    nights: int,
    *,
    scenario: str,
    population: Population,
    assumption: Assumption,
) -> SimulatedLeague:
    """One league, played night by night."""
    rng = seeded(seed, scenario, number)
    # The seeds come before the skills, whose number depends on the population.
    seeds = {kind: rng.getrandbits(64) for kind in _KINDS}
    players = names("P", population.pool + population.group)
    skill = draw_skills(rng, players)
    season = _Season(seeds, skill, population, assumption)
    for night in range(nights):
        season.play_night(night)
    group = tuple(players[population.pool :])
    return SimulatedLeague(tuple(season.moments), season.skill, group)


class _Season:
    """A league while it is played."""

    def __init__(
        self,
        seeds: Mapping[str, int],
        skill: dict[str, float],
        population: Population,
        assumption: Assumption,
    ) -> None:
        self.moments: list[Moment] = []
        self.skill = skill
        self._rng = {kind: random.Random(seed) for kind, seed in seeds.items()}
        self._edges = Edges(seeds["edges"], assumption.edge_sd)
        self._population = population
        self._assumption = assumption
        players = list(skill)
        self._outsiders = players[: population.pool]
        self._group = players[population.pool :]
        roles = self._rng["roles"]
        self._winners_only = frozenset(roles.sample(players, assumption.winners_only))
        self._fabricators = roles.sample(players, assumption.fabricators)
        self._entered: Counter[str] = Counter()

    def play_night(self, night: int) -> None:
        if night > 0 and self._assumption.step_sd:
            self._change_skills()
        self._exhibitions(night)
        pairings = [pairing for drawn in self._rounds(night) for pairing in drawn]
        for sequence, (team_a, team_b) in enumerate(pairings):
            self._play(night, sequence, team_a, team_b)
        if self._fabricators:
            self._fabricate(night, len(pairings))

    def _change_skills(self) -> None:
        low, high = SKILL_RANGE
        for player, skill in self.skill.items():
            step = self._rng["steps"].gauss(0, self._assumption.step_sd)
            self.skill[player] = max(low, min(high, skill + step))

    def _rounds(self, night: int) -> list[list[Pairing]]:
        rng, group = self._rng["schedule"], self._group
        joint = self._population.joins and (night + 1) % JOINT_NIGHTS == 0
        if not group or joint:
            return random_doubles(rng, self._outsiders + group)
        apart = random_doubles(rng, self._outsiders)
        own = self._population.group_rounds(rng, group)
        return [[*outside, *inside] for outside, inside in zip(apart, own, strict=True)]

    def _play(self, night: int, sequence: int, team_a: Team, team_b: Team) -> None:
        players = (*team_a, *team_b)
        # Every match takes the same draws, whether or not the assumption uses them.
        self_reported = self._rng["types"].random() < SELF_REPORTED_SHARE
        submitter = self._rng["submitters"].choice(players)
        wrong = self._rng["wrong scores"].random() < self._assumption.wrong_share
        # A group's own matches are all self-reported.
        if self._group and set(players) <= set(self._group):
            self_reported = True
        sd = self._assumption.self_reported_sd if self_reported else LEAGUE_FORM_SD
        games = self._games(team_a, team_b, sd, self._rng["form"], self._rng["rallies"])
        ((score_a, score_b),) = games
        a_won = score_a > score_b
        lost = submitter in (team_b if a_won else team_a)
        entered = None
        if not (self_reported and lost and submitter in self._winners_only):
            if self_reported and wrong:
                games = ((score_b, score_a),)
            match_type = MatchType.SELF_REPORTED if self_reported else MatchType.LEAGUE
            entered = entered_match(night, sequence, team_a, team_b, games, match_type)
        self._add(night, PLAYED, team_a, team_b, a_won, entered)

    def _games(
        self,
        team_a: Team,
        team_b: Team,
        sd: float,
        form: random.Random,
        rallies: random.Random,
    ) -> Games:
        # A draw of SD 1 is scaled, so that the same form is only larger in a noisier world.
        extra = sd * form.gauss(0, 1) + self._edges.between(team_a, team_b)
        share = expected_point_share(
            self._team_skill(team_a) + extra, self._team_skill(team_b), TRUTH_SCALE
        )
        return (play_game(rallies, share),)

    def _team_skill(self, team: Team) -> float:
        first, second = team
        return team_skill(self.skill[first], self.skill[second], "mean")

    def _add(
        self,
        night: int,
        place: str | None,
        team_a: Team,
        team_b: Team,
        a_won: bool | None,
        entered: Match | None,
    ) -> None:
        players = (*team_a, *team_b)
        self.moments.append(
            Moment(
                night=night,
                place=place,
                team_a=team_a,
                team_b=team_b,
                true_share=expected_point_share(
                    self._team_skill(team_a), self._team_skill(team_b), TRUTH_SCALE
                ),
                a_won=a_won,
                settled=all(self._entered[player] >= SETTLED_MATCHES for player in players),
                entered=entered,
            )
        )
        if entered is not None:
            self._entered.update(players)

    def _fabricate(self, night: int, first_sequence: int) -> None:
        """One of the four wins each match, each time with another partner."""
        made_up = collusion_slots(
            self._fabricators, len(self._fabricators) - 1, MatchType.SELF_REPORTED
        )
        for sequence, slot in enumerate(made_up, first_sequence):
            entered = entered_match(
                night, sequence, slot.team_a, slot.team_b, slot.games, slot.match_type
            )
            self._add(night, None, slot.team_a, slot.team_b, None, entered)

    def _exhibitions(self, night: int) -> None:
        rng = self._rng["exhibitions"]
        form, rallies = self._rng["exhibition form"], self._rng["exhibition rallies"]
        count = self._population.exhibitions
        if self._group:
            drawn = [(INSIDE, self._inside(rng)) for _ in range(count)]
            drawn += [(OUTSIDERS, self._against_outsiders(rng)) for _ in range(count)]
        else:
            drawn = [(EVERYONE, _doubles(rng, self._outsiders)) for _ in range(count)]
        for place, (team_a, team_b) in drawn:
            ((score_a, score_b),) = self._games(team_a, team_b, LEAGUE_FORM_SD, form, rallies)
            self._add(night, place, team_a, team_b, score_a > score_b, None)

    def _inside(self, rng: random.Random) -> Pairing:
        if self._population.paired:
            first, second = rng.sample(_pairs(self._group), 2)
            return first, second
        return _doubles(rng, self._group)

    def _against_outsiders(self, rng: random.Random) -> Pairing:
        if self._population.paired:
            team = rng.choice(_pairs(self._group))
        else:
            team = _team(rng, self._group)
        return team, _team(rng, self._outsiders)


def _team(rng: random.Random, players: Sequence[str]) -> Team:
    first, second = rng.sample(players, 2)
    return first, second


def _doubles(rng: random.Random, players: Sequence[str]) -> Pairing:
    (pairing,) = pair_up(rng.sample(players, 4))
    return pairing


def entered_match(
    night: int, sequence: int, team_a: Team, team_b: Team, games: Games, match_type: MatchType
) -> Match:
    """A match as it is entered. All four players confirm a self-reported one."""
    confirmed = match_type is MatchType.SELF_REPORTED
    return Match(
        match_id=f"n{night:03d}-s{sequence:03d}",
        team_a=team_a,
        team_b=team_b,
        games=games,
        played_on=night_date(night),
        rating_format=RatingFormat.DOUBLES,
        match_type=match_type,
        game_format=GAME,
        sequence=sequence,
        confirmed_by=frozenset({*team_a, *team_b} if confirmed else ()),
    )
