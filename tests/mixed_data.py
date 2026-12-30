# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stand-in's matches with invented singles and rally matches among them.

This makes the extra matches on its own, so that a change of the stand-in does not move them.
"""

import random
from collections import defaultdict
from datetime import date, timedelta

from open_engine import GameFormat, Match, MatchType, RatingFormat, ScoringType

from open_evaluation.dataset import MatchRecord, SubmittedVia
from open_evaluation.standin import generate

SIDE_OUT, RALLY = GameFormat(), GameFormat(ScoringType.RALLY, 15)
LOCK = date(2026, 8, 23)
STOP = date(2026, 11, 20)  # the last date of the stand-in


def mixed_records(
    *, singles: int = 12, rally_doubles: int = 10, rally_singles: int = 1
) -> list[MatchRecord]:
    """The stand-in with seed 1, and so many more matches of each kind on each of its dates.

    One match of singles is three days before the first doubles match.
    """
    records = generate(1)
    rng = random.Random(30)
    players: defaultdict[date, set[str]] = defaultdict(set)
    for record in records:
        players[record.match.played_on] |= {*record.match.team_a, *record.match.team_b}
    first = min(players)
    found = [*records, _extra(rng, 0, first - timedelta(days=3), sorted(players[first])[:2])]
    kinds = [(2, SIDE_OUT)] * singles + [(4, RALLY)] * rally_doubles + [(2, RALLY)] * rally_singles
    for day in sorted(players):
        for many, rules in kinds:
            chosen = rng.sample(sorted(players[day]), many)
            found.append(_extra(rng, len(found) - len(records), day, chosen, rules))
    return found


def _extra(
    rng: random.Random, number: int, day: date, chosen: list[str], rules: GameFormat = SIDE_OUT
) -> MatchRecord:
    half = len(chosen) // 2
    lower = rng.randrange(rules.points_to - 1)
    won = rng.random() < 0.55
    points = (rules.points_to, lower) if won else (lower, rules.points_to)
    match = Match(
        match_id=f"M-TEST-0001-{number:04d}",
        team_a=tuple(sorted(chosen[:half])),
        team_b=tuple(sorted(chosen[half:])),
        games=(points,),
        played_on=day,
        rating_format=RatingFormat.DOUBLES if half == 2 else RatingFormat.SINGLES,
        match_type=MatchType.LEAGUE,
        best_of=1,
        game_format=rules,
        sequence=1000 + number,
    )
    return MatchRecord(match, None, None, SubmittedVia.USER, match.team_a[0], "A")
