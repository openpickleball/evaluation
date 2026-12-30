# SPDX-License-Identifier: AGPL-3.0-or-later
"""A synthetic matches.csv, so that the evaluation can run without private data.

Every player, match and score is invented by a seeded generator. The shape
follows the first evaluation's data: 189 players, 52 dates and about 1,600
doubles matches. The numbers it leads to say nothing about real play.

An invented true skill is the only measure of how well a player plays. It takes
a small random step between dates, and it decides the chance to win each rally.

With every group there are singles and rally matches too, on the league nights. They are
invented apart, so the other matches are the same with and without them. The same goes for the
players' own estimates of their rating, which are made from their skill at the start.
"""

import argparse
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

from open_engine import GameFormat, Match, MatchType, RatingFormat, ScoringType, ledger_order

from . import OpenEvalError
from .dataset import MATCHES_FILE, MatchRecord, SubmittedVia, write_matches
from .eligibility import (
    RALLY_DOUBLES,
    RALLY_SINGLES,
    SIDE_OUT_SINGLES,
    SINGLES_FAMILY,
    Group,
)
from .estimates import ESTIMATES_FILE, estimates_csv
from .output import say
from .paths import private_path
from .validate import validate

FIRST_NIGHT = date(2025, 8, 3)
HISTORY_END = date(2026, 8, 23)
LAST_SUNDAY = date(2026, 11, 15)
HISTORY_NIGHTS = 40
LATER_NIGHTS = 6
TOURNAMENT_DATES = (
    date(2026, 8, 21),
    date(2026, 9, 25),
    date(2026, 10, 9),
    date(2026, 10, 23),
    date(2026, 11, 6),
    date(2026, 11, 20),
)
ROUNDS = 4
FIRST_LEAGUE_PLAYERS = 60
JOINING_LEAGUE_PLAYERS = 45
TOURNAMENT_ONLY_PLAYERS = 84
SKILL_MEAN = 3.55
SKILL_SD = 0.45
SKILL_RANGE = (2.4, 5.2)
WEEKLY_DRIFT_SD = 0.012
RALLY_SLOPE = 0.35
# The share of a tournament's entrants who never play in the league.
FIRST_TOURNAMENT_ONLY_SHARE = 0.25
LATER_TOURNAMENT_ONLY_SHARE = 0.5

# The other groups, on each league night. Few people play singles, so they meet often.
SINGLES_PLAYERS = 24
SINGLES_MATCHES = 16
RALLY_DOUBLES_MATCHES = 14
RALLY_SINGLES_MATCHES = 1
RALLY_LENGTHS = (11, 15, 21)

# How many of the players give an estimate, and how far it is from their skill at the start.
ESTIMATE_SHARE = 0.6
ESTIMATE_SD = 0.4
ESTIMATE_RANGE = (2.0, 8.0)

GAME = GameFormat()  # side-out to 11, win by 2, no cap
CLUB = "C-TEST-0001"
LEAGUE_APP = "S-testleague"
TOURNAMENT_USER = "S-testdesk"


@dataclass
class _LeaguePlayer:
    code: str
    attendance: float
    joins: date


type _Team = tuple[str, str]


def _clip_skill(skill: float) -> float:
    low, high = SKILL_RANGE
    return max(low, min(high, skill))


def _sundays(first: date, last: date) -> list[date]:
    return [first + timedelta(days=days) for days in range(0, (last - first).days + 1, 7)]


def _league_nights(rng: random.Random) -> list[date]:
    history = _sundays(FIRST_NIGHT, HISTORY_END)
    later = _sundays(HISTORY_END + timedelta(days=7), LAST_SUNDAY)
    middle = rng.sample(history[1:-1], HISTORY_NIGHTS - 2)
    return sorted([history[0], history[-1], *middle, *rng.sample(later, LATER_NIGHTS)])


def rally_game(rng: random.Random, rally_a: float, points_to: int) -> tuple[int, int]:
    """The points of one game in which every rally scores, won by 2."""
    score = [0, 0]
    while max(score) < points_to or abs(score[0] - score[1]) < GAME.win_by:
        score[0 if rng.random() < rally_a else 1] += 1
    return score[0], score[1]


def side_out_game(rng: random.Random, rally_a: float, servers: int = 2) -> tuple[int, int]:
    """The points of one game, when team A wins each rally with chance rally_a.

    Only the serving team scores. The first service turn has one server, and
    every later one has two, or one in singles.
    """
    score = [0, 0]
    serving = 0 if rng.random() < 0.5 else 1
    servers_left = 1
    while True:
        winner = 0 if rng.random() < rally_a else 1
        if winner == serving:
            score[serving] += 1
            if max(score) >= GAME.points_to and abs(score[0] - score[1]) >= GAME.win_by:
                return score[0], score[1]
        else:
            servers_left -= 1
            if servers_left == 0:
                serving, servers_left = 1 - serving, servers


class _Season:
    """The matches so far, and the true skills as they stand on the current day."""

    def __init__(self, seed: int, *, every_group: bool = False) -> None:
        self.rng = random.Random(seed)
        self.records: list[MatchRecord] = []
        # The other groups draw from a generator of their own, and move nothing of the rest.
        self.others = random.Random(f"every group {seed}") if every_group else None
        self.other_records: list[MatchRecord] = []

    def play_all(self) -> list[MatchRecord]:
        nights = _league_nights(self.rng)
        self._invent_players(nights)
        days = sorted([*nights, *TOURNAMENT_DATES])
        for previous, day in zip([None, *days], days, strict=False):
            if previous is not None:
                self._drift((day - previous).days / 7)
            if day in TOURNAMENT_DATES:
                self._tournament(day)
            else:
                self._league_night(day, (day - nights[0]) / (nights[-1] - nights[0]))
                if self.others is not None:
                    self._other_groups(self.others, day)
        return sorted(
            [*self.records, *self.other_records], key=lambda record: ledger_order(record.match)
        )

    def _invent_players(self, nights: Sequence[date]) -> None:
        rng = self.rng
        league_size = FIRST_LEAGUE_PLAYERS + JOINING_LEAGUE_PLAYERS
        numbers = rng.sample(range(10_000), league_size + TOURNAMENT_ONLY_PLAYERS)
        codes = [f"P-TEST-{number:04d}" for number in numbers]
        self.skill = {code: _clip_skill(rng.gauss(SKILL_MEAN, SKILL_SD)) for code in codes}
        self.first_skill = dict(self.skill)
        self.league = [
            _LeaguePlayer(
                code=code,
                attendance=rng.uniform(0.35, 0.9),
                joins=nights[0] if index < FIRST_LEAGUE_PLAYERS else rng.choice(nights[1:]),
            )
            for index, code in enumerate(codes[:league_size])
        ]
        # Each of the others always enters one later tournament, so most of them
        # are new there, as in the first evaluation's data.
        later = TOURNAMENT_DATES[1:]
        self.home_tournament = {
            code: later[index % len(later)] for index, code in enumerate(codes[league_size:])
        }

    def _drift(self, weeks: float) -> None:
        sd = WEEKLY_DRIFT_SD * math.sqrt(weeks)
        for code, skill in self.skill.items():
            self.skill[code] = _clip_skill(skill + self.rng.gauss(0, sd))

    def _play(
        self,
        team_a: _Team,
        team_b: _Team,
        *,
        day: date,
        sequence: int,
        best_of: int = 1,
        event: str | None = None,
    ) -> tuple[bool, int]:
        """Play and record a match. Returns whether team A won, and its lead in points."""
        gap = sum(self.skill[code] for code in team_a) - sum(self.skill[code] for code in team_b)
        rally_a = 1 / (1 + math.exp(-RALLY_SLOPE * gap / 2))
        games: list[tuple[int, int]] = []
        wins = [0, 0]
        while max(wins) * 2 <= best_of:
            points_a, points_b = side_out_game(self.rng, rally_a)
            games.append((points_a, points_b))
            wins[points_a < points_b] += 1
        result = wins[0] > wins[1], sum(points_a - points_b for points_a, points_b in games)
        first, second = sorted(team_a), sorted(team_b)
        if second < first:
            first, second = second, first
            games = [(points_b, points_a) for points_a, points_b in games]
        match = Match(
            match_id=f"M-TEST-0000-{len(self.records) + 1:04d}",
            team_a=tuple(first),
            team_b=tuple(second),
            games=tuple(games),
            played_on=day,
            rating_format=RatingFormat.DOUBLES,
            match_type=MatchType.LEAGUE if event is None else MatchType.TOURNAMENT,
            best_of=best_of,
            game_format=GAME,
            sequence=sequence,
        )
        self.records.append(
            MatchRecord(
                match=match,
                event=event,
                club=CLUB,
                submitted_via=SubmittedVia.APP if event is None else SubmittedVia.USER,
                submitter=LEAGUE_APP if event is None else TOURNAMENT_USER,
                submitter_team=None,
            )
        )
        return result

    def _league_night(self, day: date, progress: float) -> None:
        """Four rounds on about four courts at first and ten later, reshuffled every round."""
        rng = self.rng
        joining = [player.code for player in self.league if player.joins == day]
        attending = [
            player.code
            for player in self.league
            if player.joins < day and rng.random() < player.attendance
        ]
        courts = min(
            round(4 + 6 * progress) + rng.randint(-1, 1), (len(joining) + len(attending)) // 4
        )
        playing = joining[: 4 * courts]
        playing += rng.sample(attending, 4 * courts - len(playing))
        sequence = 0
        for _ in range(ROUNDS):
            rng.shuffle(playing)
            for start in range(0, len(playing), 4):
                a1, a2, b1, b2 = playing[start : start + 4]
                self._play((a1, a2), (b1, b2), day=day, sequence=sequence)
                sequence += 1

    def _other_groups(self, rng: random.Random, day: date) -> None:
        """Singles and rally matches after the league's own, by players of that night."""
        tonight = [record.match for record in self.records if record.match.played_on == day]
        players = sorted({code for match in tonight for code in (*match.team_a, *match.team_b)})
        first = [player.code for player in self.league[:SINGLES_PLAYERS]]
        in_singles = [code for code in players if code in first]
        for group, many, among in (
            (SIDE_OUT_SINGLES, SINGLES_MATCHES, in_singles),
            (RALLY_DOUBLES, RALLY_DOUBLES_MATCHES, players),
            (RALLY_SINGLES, RALLY_SINGLES_MATCHES, in_singles),
        ):
            for _ in range(many):
                self._play_other(rng, group, day, among)

    def _play_other(
        self, rng: random.Random, group: Group, day: date, among: Sequence[str]
    ) -> None:
        size = 1 if group.formats == SINGLES_FAMILY else 2
        if len(among) < 2 * size:
            # Too few of them came that night. Nothing is drawn, so all else stays the same.
            return
        chosen = rng.sample(among, 2 * size)
        team_a, team_b = sorted((tuple(sorted(chosen[:size])), tuple(sorted(chosen[size:]))))
        gap = sum(self.skill[code] for code in team_a) - sum(self.skill[code] for code in team_b)
        rally_a = 1 / (1 + math.exp(-RALLY_SLOPE * gap / size))
        if group.scoring is ScoringType.RALLY:
            rules = GameFormat(ScoringType.RALLY, rng.choice(RALLY_LENGTHS))
            points = rally_game(rng, rally_a, rules.points_to)
        else:
            rules, points = GAME, side_out_game(rng, rally_a, servers=size)
        number = len(self.other_records) + 1
        match = Match(
            match_id=f"M-TEST-0001-{number:04d}",
            team_a=team_a,
            team_b=team_b,
            games=(points,),
            played_on=day,
            rating_format=RatingFormat.SINGLES if size == 1 else RatingFormat.DOUBLES,
            match_type=MatchType.LEAGUE,
            best_of=1,
            game_format=rules,
            sequence=len(self.records) + number,
        )
        self.other_records.append(
            MatchRecord(match, None, CLUB, SubmittedVia.APP, LEAGUE_APP, None)
        )

    def _tournament(self, day: date) -> None:
        """One day with two divisions, each of three or four pools of four fixed teams."""
        rng = self.rng
        pools = [rng.choice((3, 4)), rng.choice((3, 4))]
        size = 8 * sum(pools)
        first = day == TOURNAMENT_DATES[0]
        only_share = FIRST_TOURNAMENT_ONLY_SHARE if first else LATER_TOURNAMENT_ONLY_SHARE
        entrants = [code for code, home in self.home_tournament.items() if home == day]
        others = [code for code, home in self.home_tournament.items() if home != day]
        entrants += rng.sample(others, round(only_share * size) - len(entrants))
        league = [player.code for player in self.league if player.joins <= day]
        entrants += rng.sample(league, size - len(entrants))
        entrants.sort(key=lambda code: (self.skill[code], code))

        event = f"E-TEST-{TOURNAMENT_DATES.index(day) + 1:04d}"
        split = 8 * pools[0]
        sequence = 0
        for division in (entrants[:split], entrants[split:]):
            sequence = self._division(division, day, event, sequence)

    def _division(self, players: list[str], day: date, event: str, sequence: int) -> int:
        """Play the pools, semifinals, bronze match and final. Returns the next sequence."""

        def play(team_a: _Team, team_b: _Team, best_of: int = 1) -> tuple[bool, int]:
            nonlocal sequence
            sequence += 1
            return self._play(
                team_a, team_b, day=day, sequence=sequence - 1, best_of=best_of, event=event
            )

        self.rng.shuffle(players)
        teams: list[_Team] = list(zip(players[::2], players[1::2], strict=True))
        wins = dict.fromkeys(teams, 0)
        leads = dict.fromkeys(teams, 0)
        for start in range(0, len(teams), 4):
            for team_a, team_b in combinations(teams[start : start + 4], 2):
                won, lead = play(team_a, team_b)
                wins[team_a if won else team_b] += 1
                leads[team_a] += lead
                leads[team_b] -= lead
        seeds = sorted(teams, key=lambda team: (-wins[team], -leads[team], team))
        finalists, others = [], []
        for team_a, team_b in ((seeds[0], seeds[3]), (seeds[1], seeds[2])):
            won, _ = play(team_a, team_b)
            finalists.append(team_a if won else team_b)
            others.append(team_b if won else team_a)
        play(*others, best_of=3)
        play(*finalists, best_of=3)
        return sequence


def generate(seed: int, every_group: bool = False) -> list[MatchRecord]:
    """The stand-in's matches in order of play. The same seed always gives the same ones.

    They are side-out doubles, and with every group also singles and rally matches among them.
    """
    return _Season(seed, every_group=every_group).play_all()


def generate_estimates(seed: int) -> dict[str, float]:
    """What a share of the stand-in's players say of their own rating.

    They draw from a generator of their own, so the matches of the seed stay the same.
    """
    season = _Season(seed)
    matches = [record.match for record in season.play_all()]
    playing = {code for match in matches for code in (*match.team_a, *match.team_b)}
    rng = random.Random(f"estimates {seed}")
    low, high = ESTIMATE_RANGE
    estimates = {}
    for code, skill in season.first_skill.items():
        gives, error = rng.random() < ESTIMATE_SHARE, rng.gauss(0, ESTIMATE_SD)
        # Only a player with a match has a row.
        if gives and code in playing:
            estimates[code] = round(max(low, min(high, skill + error)), 2)
    return estimates


def write_stand_in(
    out: Path, seed: int, every_group: bool = False, estimates: bool = False
) -> None:
    """Write a stand-in to a new or empty folder outside every checkout.

    That is its matches.csv, and with estimates its estimates.csv too.
    """
    # validate refuses a data folder inside a checkout, so none is written there.
    folder = private_path(out)
    if folder.exists() and any(folder.iterdir()):
        raise OpenEvalError(f"{out} is not empty. Choose a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    write_matches(folder / MATCHES_FILE, generate(seed, every_group))
    if estimates:
        (folder / ESTIMATES_FILE).write_bytes(estimates_csv(generate_estimates(seed)))


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser("stand-in", help="write synthetic matches to try the package on")
    parser.add_argument("--out", type=Path, required=True, help="a new or empty folder")
    parser.add_argument("--seed", type=int, required=True, help="the seed of the generator")
    parser.add_argument("--every-group", action="store_true", help="add singles and rally matches")
    parser.add_argument(
        "--estimates", action="store_true", help="add the players' own estimates of their rating"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    write_stand_in(args.out, args.seed, args.every_group, args.estimates)
    summary = validate(args.out)
    say(f"matches: {summary.matches}")
    if summary.estimates is not None:
        say(f"estimates: {summary.estimates}")
    say(f"data_version: {summary.data_version}")
    return 0
