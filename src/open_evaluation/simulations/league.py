# SPDX-License-Identifier: AGPL-3.0-or-later
"""Simulated doubles leagues, in which the true skill of every player is known.

No match depends on a rating, so a league is made once and can then be rated in
any way. The order of the random draws is part of the published results: one more
or one fewer changes every number after it.
"""

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from open_engine import GameFormat, Match, MatchType, RatingFormat, expected_point_share

START = date(2025, 1, 6)  # league night 0, and every later one is a week after the last
SKILL_MEAN = 3.8
SKILL_SD = 0.5
SKILL_RANGE = (2.5, 5.5)
# The side-out scale of the games. A true skill is a rating on this scale.
TRUTH_SCALE = 2.9
GAME = GameFormat()  # side-out to 11, win by 2, no cap
MODELS = ("mean", "weaker-weighted")

type Team = tuple[str, str]
type Pairing = tuple[Team, Team]
type Games = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Slot:
    """A match before it is played. With games, its score is fixed."""

    team_a: Team
    team_b: Team
    sequence: int
    match_type: MatchType = MatchType.LEAGUE
    games: Games | None = None
    confirmed_by: frozenset[str] = frozenset()

    @property
    def players(self) -> tuple[str, ...]:
        return self.team_a + self.team_b


@dataclass(frozen=True)
class League:
    """The matches of every night, and who was in the pool on that night."""

    nights: tuple[tuple[Match, ...], ...]
    skill: Mapping[str, float]  # every player who was ever in the pool
    active: tuple[tuple[str, ...], ...]

    def __post_init__(self) -> None:
        if len(self.nights) != len(self.active):
            raise ValueError("a league needs the active players of every night")

    @property
    def last_day(self) -> date:
        return night_date(len(self.nights) - 1)


def seeded(seed: int, scenario: str, replicate: int) -> random.Random:
    """The generator of one replicate. A text seed does not depend on PYTHONHASHSEED."""
    return random.Random(f"{seed}-{scenario}-{replicate}")


def night_date(night: int) -> date:
    return START + timedelta(weeks=night)


def names(prefix: str, count: int, digits: int = 2) -> list[str]:
    return [f"{prefix}{number:0{digits}d}" for number in range(1, count + 1)]


def draw_skills(
    rng: random.Random, players: Iterable[str], mean: float = SKILL_MEAN, sd: float = SKILL_SD
) -> dict[str, float]:
    low, high = SKILL_RANGE
    return {player: max(low, min(high, rng.gauss(mean, sd))) for player in players}


def team_skill(first: float, second: float, model: str) -> float:
    """A team's true skill. In the weaker-weighted model the weaker player counts twice."""
    if model == "mean":
        return (first + second) / 2
    if model == "weaker-weighted":
        return (2 * min(first, second) + max(first, second)) / 3
    raise ValueError(f"unknown truth model {model!r}")


def pair_up(players: Sequence[str]) -> list[Pairing]:
    """The players four by four, in their order."""
    return [
        ((players[at], players[at + 1]), (players[at + 2], players[at + 3]))
        for at in range(0, len(players) - 3, 4)
    ]


def draw_round(
    rng: random.Random,
    present: Sequence[str],
    courts: int,
    must_play: frozenset[str] = frozenset(),
) -> list[Pairing]:
    """One round of random doubles. Whoever finds no seat sits out, but never a must_play player."""
    seats = courts * 4
    if len(present) < seats:
        raise ValueError(f"{courts} courts need {seats} players, and {len(present)} are present")
    playing = list(present)
    if len(present) > seats:
        playing = [player for player in present if player in must_play]
        others = [player for player in present if player not in must_play]
        playing += rng.sample(others, seats - len(playing))
    rng.shuffle(playing)
    return pair_up(playing)


def slots(pairings: Iterable[Pairing], first_sequence: int) -> list[Slot]:
    return [Slot(a, b, sequence) for sequence, (a, b) in enumerate(pairings, first_sequence)]


def shuffled_night(
    rng: random.Random,
    players: Sequence[str],
    rounds: int,
    must_play: frozenset[str] = frozenset(),
) -> list[Slot]:
    """The rounds of one night, on as many courts as the players fill."""
    courts = len(players) // 4
    return [
        slot
        for number in range(rounds)
        for slot in slots(draw_round(rng, players, courts, must_play), number * courts)
    ]


def _play_game(rng: random.Random, share: float) -> tuple[int, int]:
    """One game in which team A wins each rally, and with it a point, with chance share."""
    score_a = score_b = 0
    while max(score_a, score_b) < GAME.points_to or abs(score_a - score_b) < GAME.win_by:
        if rng.random() < share:
            score_a += 1
        else:
            score_b += 1
    return score_a, score_b


def play(
    rng: random.Random,
    scheduled: Iterable[Slot],
    skill: Mapping[str, float],
    night: int,
    model: str = "mean",
) -> list[Match]:
    """Play matches of one night in order, each a single game."""
    played = []
    for slot in scheduled:
        games = slot.games
        if games is None:
            skill_a, skill_b = (
                team_skill(skill[first], skill[second], model)
                for first, second in (slot.team_a, slot.team_b)
            )
            games = (_play_game(rng, expected_point_share(skill_a, skill_b, TRUTH_SCALE)),)
        played.append(
            Match(
                match_id=f"n{night:03d}-s{slot.sequence:03d}",
                team_a=slot.team_a,
                team_b=slot.team_b,
                games=games,
                played_on=night_date(night),
                rating_format=RatingFormat.DOUBLES,
                match_type=slot.match_type,
                game_format=GAME,
                sequence=slot.sequence,
                confirmed_by=slot.confirmed_by,
            )
        )
    return played


def play_league(
    rng: random.Random,
    schedule: Sequence[Sequence[Slot]],
    skill: Mapping[str, float],
    model: str = "mean",
) -> League:
    """Play a whole schedule with every player in the pool from the first night."""
    return League(
        nights=tuple(
            tuple(play(rng, night, skill, number, model)) for number, night in enumerate(schedule)
        ),
        skill=skill,
        active=(tuple(skill),) * len(schedule),
    )
