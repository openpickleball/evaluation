# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up matches on which a change of a label only is checked (METHOD.md section 9).

Anyone can make them again from this repository, and the record of a check names their sha256.
They are two seasons of the stand-in, far enough apart that most players come back after more
than a year.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta

from open_engine import Match, MatchType, RatingFormat

from .candidate import with_singles
from .dataset import MatchRecord, SubmittedVia, matches_csv
from .standin import CLUB, GAME, LEAGUE_APP, generate

_SEED = 1
_NEXT_SEASON = timedelta(days=560)
_SELF_REPORTED_EVERY = 5
# The stand-in gives no player a code of this form. v1 declines a fifth self-reported match of
# the same two teams within 90 days.
_REPEATING = tuple(f"P-MADE-{number:04d}" for number in range(1, 5))
_FIRST_REPEAT = date(2026, 3, 2)
_REPEATS = 6


def made_up_matches() -> bytes:
    """The matches.csv of the made-up matches. It is the same each time."""
    records = [
        replace(record, match=match)
        for record in _doubles()
        for match in with_singles([record.match])
    ]
    # with_singles gives ids that no matches.csv can hold.
    return matches_csv(
        replace(record, match=replace(record.match, match_id=f"M-TEST-0000-{number:04d}"))
        for number, record in enumerate(records, start=1)
    )


def _doubles() -> Iterator[MatchRecord]:
    """The doubles: both seasons, with every fifth match self-reported, and the repeats."""
    season = generate(_SEED)
    later = (
        replace(one, match=replace(one.match, played_on=one.match.played_on + _NEXT_SEASON))
        for one in season
    )
    for number, record in enumerate((*season, *later)):
        yield record if number % _SELF_REPORTED_EVERY else _self_reported(record)
    for number in range(_REPEATS):
        yield _self_reported(_repeat(_FIRST_REPEAT + timedelta(days=number)))


def _self_reported(record: MatchRecord) -> MatchRecord:
    """The match as its players report it. The first player of each team confirms the score."""
    match = record.match
    confirmed = frozenset({match.team_a[0], match.team_b[0]})
    return replace(
        record,
        match=replace(match, match_type=MatchType.SELF_REPORTED, confirmed_by=confirmed),
        event=None,
    )


def _repeat(day: date) -> MatchRecord:
    """A match of the four players who meet each other every day."""
    return MatchRecord(
        match=Match(
            match_id="repeat",
            team_a=_REPEATING[:2],
            team_b=_REPEATING[2:],
            games=((11, 7),),
            played_on=day,
            rating_format=RatingFormat.DOUBLES,
            game_format=GAME,
        ),
        event=None,
        club=CLUB,
        submitted_via=SubmittedVia.APP,
        submitter=LEAGUE_APP,
        submitter_team=None,
    )
