# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up matches on which a change of a label only is checked (METHOD.md section 9).

Anyone can make them again from this repository, and the record of a check names their sha256.
They are two seasons of the stand-in, far enough apart that most players come back after more
than a year, with every kind of match that a matches.csv can hold. A few more matches are planted
for the settings that no season reaches: the limits on self-reported matches and the two ends of
the rating scale. tests/test_label_settings.py shows that a change of any setting shows here.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta

from open_engine import GameFormat, Match, MatchType, RatingFormat, ScoringType

from .candidate import with_singles
from .dataset import MatchRecord, SubmittedVia, matches_csv
from .standin import CLUB, GAME, LEAGUE_APP, TOURNAMENT_USER, generate

_SEED = 1
_NEXT_SEASON = timedelta(days=560)
_SELF_REPORTED_EVERY = 5
_REC_VERIFIED_EVERY = 7
# Every second match has one of these in turn. The others keep the stand-in's format.
_OTHER_GAMES = (
    GameFormat(ScoringType.RALLY, 11),
    GameFormat(ScoringType.RALLY, 15),
    GameFormat(ScoringType.RALLY, 21),
    GameFormat(ScoringType.SIDE_OUT, 15),
    GameFormat(ScoringType.SIDE_OUT, 21),
    GameFormat(ScoringType.SIDE_OUT, 11, win_by=1),
    GameFormat(ScoringType.RALLY, 21, cap=25),
)
# The stand-in gives no player a code of this form. v2 declines a fifth self-reported match of
# the same two teams within 90 days, and one that only one team confirmed.
_REPEATING = tuple(f"P-MADE-{number:04d}" for number in range(1, 5))
_FIRST_REPEAT = date(2026, 3, 2)
_REPEATS = 6
_AT_THE_WINDOW = tuple(f"P-MADE-{number:04d}" for number in range(5, 9))
# The second is 90 days after the first, and the third 91 days after the second.
_WINDOW_DAYS = (0, 90, 181)
_ONE_TEAM_DAY = 300
# One player wins every match and four lose nearly all, each time after a long break, because a
# rating moves fast only when its RD is high. After about 100 matches v2 has stopped the winner at
# its highest rating and the others at its lowest. v1 takes about 220. The winner always has
# one of the four as partner: beside a strong partner the team would be so much the favourite that
# it gained nothing.
_WINNER = "P-MADE-0009"
_BETWEEN = ("P-MADE-0010", "P-MADE-0011")
_LOSERS = tuple(f"P-MADE-{number:04d}" for number in range(12, 16))
_FIRST_CLIMB = date(1959, 1, 1)
_CLIMB_BREAK = timedelta(days=200)
_CLIMBS = 120
_CLIMB_GAME = GameFormat(ScoringType.SIDE_OUT, 21)
# The same in singles, where no partner can keep the winner from being the favourite. Two strong
# players pass each other in turn: the one who comes back from a long break wins five times and
# gains much, and the other, who kept playing, loses little. Two weak players do the reverse. In
# between, the strong one who plays on beats the weak one who plays on. So the gap between the
# two players of a match grows step by step to the full width of the scale, which v2 reaches
# after about 150 matches and v1 after about 300. A limit on that gap, wherever it is set, then
# declines a match.
_STRONG = ("P-MADE-0016", "P-MADE-0017")
_WEAK = ("P-MADE-0018", "P-MADE-0019")
_FIRST_DUEL = date(1800, 1, 1)
_DUEL_BREAK = timedelta(days=400)
_DUEL_ROUNDS = 24
_COMEBACK_WINS = 5
_DUELS_BETWEEN = 8


def made_up_matches() -> bytes:
    """The matches.csv of the made-up matches. It is the same each time."""
    records = [
        *(
            replace(record, match=match)
            for record in (*_seasons(), *_reported())
            for match in with_singles([record.match])
        ),
        *_climb(),
        *_duels(),
    ]
    # with_singles gives ids that no matches.csv can hold.
    return matches_csv(
        replace(record, match=replace(record.match, match_id=f"M-TEST-0000-{number:04d}"))
        for number, record in enumerate(records, start=1)
    )


def _seasons() -> Iterator[MatchRecord]:
    """The doubles of both seasons, in every format and of every type."""
    season = generate(_SEED)
    later = (
        replace(one, match=replace(one.match, played_on=one.match.played_on + _NEXT_SEASON))
        for one in season
    )
    for number, record in enumerate((*season, *later)):
        match = _longer(record.match) if number % 4 < 2 else record.match
        if number % 2:
            match = _in_format(match, _OTHER_GAMES[number // 2 % len(_OTHER_GAMES)])
        changed = replace(record, match=match)
        if number % _SELF_REPORTED_EVERY == 0:
            changed = _self_reported(changed)
        elif number % _REC_VERIFIED_EVERY == 0:
            changed = replace(
                changed, match=replace(match, match_type=MatchType.REC_VERIFIED), event=None
            )
        yield changed


def _longer(match: Match) -> Match:
    """A best of 3 as a best of 5: the loser wins one more game, and then the winner."""
    if match.best_of != 3:
        return match
    last = match.games[-1]
    return replace(match, best_of=5, games=(*match.games, last[::-1], last))


def _in_format(match: Match, form: GameFormat) -> Match:
    """The match in another format, with the same winner and lead in every game."""
    games = tuple(
        (form.points_to, form.points_to - a + b)
        if a > b
        else (form.points_to - b + a, form.points_to)
        for a, b in match.games
    )
    return replace(match, game_format=form, games=games)


def _self_reported(record: MatchRecord, teams: int = 2) -> MatchRecord:
    """The match as its players report it. The first player of each of these teams confirms it."""
    match = record.match
    confirmed = frozenset(team[0] for team in (match.team_a, match.team_b)[:teams])
    return replace(
        record,
        match=replace(match, match_type=MatchType.SELF_REPORTED, confirmed_by=confirmed),
        event=None,
    )


def _reported() -> Iterator[MatchRecord]:
    """The self-reported matches of two foursomes who each meet more than once."""
    for number in range(_REPEATS):
        yield _self_reported(_planted(_REPEATING, _FIRST_REPEAT + timedelta(days=number)))
    for days in _WINDOW_DAYS:
        yield _self_reported(_planted(_AT_THE_WINDOW, _FIRST_REPEAT + timedelta(days=days)))
    alone = _planted(_AT_THE_WINDOW, _FIRST_REPEAT + timedelta(days=_ONE_TEAM_DAY))
    yield _self_reported(alone, teams=1)


def _climb() -> Iterator[MatchRecord]:
    """The matches that take ratings to both ends of the scale."""
    for number in range(_CLIMBS):
        day = _FIRST_CLIMB + number * _CLIMB_BREAK
        partner, *losing = (_LOSERS[(number + place) % len(_LOSERS)] for place in range(3))
        for sequence, players in enumerate(
            ((_WINNER, partner, *_BETWEEN), (*_BETWEEN, *losing)), start=1
        ):
            yield _one_sided(_planted(players, day), sequence)


def _duels() -> Iterator[MatchRecord]:
    """The singles that take ratings to both ends of the scale, and then across all of it."""
    day = _FIRST_DUEL
    for number in range(_DUEL_ROUNDS):
        back, playing = _STRONG[:: 1 if number % 2 else -1]
        weak, back_too = _WEAK[:: 1 if number % 2 else -1]
        first = [(back, playing)] * _COMEBACK_WINS + [(back_too, weak)]
        for sequence, players in enumerate(first, start=1):
            yield _one_sided(_planted(players, day), sequence)
        for _ in range(_DUELS_BETWEEN):
            day += _DUEL_BREAK
            yield _one_sided(_planted((back, weak), day), 0)


def _one_sided(record: MatchRecord, sequence: int) -> MatchRecord:
    """The match as one of a tournament that its winners win without losing a point."""
    match = replace(
        record.match,
        sequence=sequence,
        match_type=MatchType.TOURNAMENT,
        game_format=_CLIMB_GAME,
        best_of=3,
        games=((_CLIMB_GAME.points_to, 0),) * 2,
    )
    return replace(record, match=match, submitted_via=SubmittedVia.USER, submitter=TOURNAMENT_USER)


def _planted(players: tuple[str, ...], day: date) -> MatchRecord:
    """A match that the first half of these players win: singles of two, or doubles of four."""
    half = len(players) // 2
    return MatchRecord(
        match=Match(
            match_id="planted",
            team_a=players[:half],
            team_b=players[half:],
            games=((11, 7),),
            played_on=day,
            rating_format=RatingFormat.DOUBLES if half == 2 else RatingFormat.SINGLES,
            game_format=GAME,
        ),
        event=None,
        club=CLUB,
        submitted_via=SubmittedVia.APP,
        submitter=LEAGUE_APP,
        submitter_team=None,
    )
