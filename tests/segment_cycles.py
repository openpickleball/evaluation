# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scored cycles with enough matches for the results by match type, club and rating band."""

import random
from datetime import timedelta

from conftest import player
from lock_repo import FIRST_LOCK
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    STOP,
    WINDOW,
    _doubles,
)

GROUPS = 10
KINDS = ("league", "tournament", "rec_verified")
DAYS = (STOP - FIRST_LOCK).days


def club_code(number: int) -> str:
    return f"C-TEST-{8000 + number:04d}"


def club_rows(clubs: int, matches: int = 60, others: int = 60) -> tuple[dict[str, str], ...]:
    """A scoring export with this many clubs of about so many matches, and others with no club.

    The players are in ten groups of four, who have five matches each before the lock. Some
    groups win more than others, so that the bins and the rating bands differ.
    """
    rng = random.Random(clubs)
    before = [
        _doubles(2000 + 10 * group + n, FIRST_LOCK - timedelta(days=9 - n), 0, **four(rng, n))
        for group in range(GROUPS)
        for n in range(9)
        for four in (_four_of(group),)
    ]
    places = [n % clubs for n in range(clubs * matches)] + [None] * others
    rng.shuffle(places)
    window = []
    for number, place in enumerate(places):
        four = _four_of(rng.randrange(GROUPS))
        kind = rng.choice(KINDS)
        changes = {
            "club": "" if place is None else club_code(place),
            "match_type": kind,
            "event": "E-TEST-0001" if kind == "tournament" else "",
        }
        day = FIRST_LOCK + timedelta(days=1 + number % DAYS)
        window.append(_doubles(3000 + number, day, 0, **four(rng, number), **changes))
    return (*HISTORY, LATE, *before, *WINDOW, *window, *AFTER)


def _four_of(group: int):
    """What changes in a row for a match of the four players of this group."""
    first, second, third, fourth = (player(41 + 4 * group + n) for n in range(4))
    pairs = (((first, second), (third, fourth)), ((first, third), (second, fourth)))

    def changes(rng: random.Random, number: int) -> dict[str, str]:
        team_a, team_b = pairs[number % 2]
        strong = rng.random() < 0.5 + 0.04 * group
        return {
            "team_a": ";".join(team_a),
            "team_b": ";".join(team_b),
            "games": rng.choice(("11-2", "11-5", "11-7")) if strong else "8-11",
            "submitter": team_a[0],
            "submitter_team": "A",
        }

    return changes
