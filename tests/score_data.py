# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented exports for the tests of a score."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import timedelta
from typing import Any

from open_engine import Config, Match, MatchType

from conftest import DAY, engine_match, match_id, player
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.cycle_plan import Candidate, CyclePlan
from open_evaluation.dataset import MatchRecord, SubmittedVia
from open_evaluation.release import Release
from test_release import RELEASE as CURRENT


def records_of(matches: Iterable[Match]) -> list[MatchRecord]:
    """The matches as rows of matches.csv, each submitted by its first player."""
    return [
        MatchRecord(
            match=match,
            event=None,
            club=None,
            submitted_via=SubmittedVia.USER,
            submitter=match.team_a[0],
            submitter_team="A",
        )
        for match in matches
    ]


LOCK_DAY, STOP_DAY = 10, 40
LOCK, STOP = DAY + timedelta(days=LOCK_DAY), DAY + timedelta(days=STOP_DAY)
CFG = Config.published(CURRENT.parameter_set)
RELEASE = Release("1.0.0", "4" * 64, CURRENT.parameter_set, CFG.parameter_fingerprint())
NO_CANDIDATE = CyclePlan(1, "none", None, None, False, None, None)


def plan_with(candidate: Candidate) -> CyclePlan:
    return CyclePlan(1, "parameter-set", candidate, None, False, None, None)


def self_reported(number: int, day: int, **changes: Any) -> Match:
    """A self-reported match that a player of each team confirmed."""
    match = engine_match(number, day=day, match_type=MatchType.SELF_REPORTED, **changes)
    return replace(match, confirmed_by=frozenset({match.team_a[0], match.team_b[0]}))


def small_ledger() -> list[Match]:
    """Six matches before the lock and seven after it, all with the same four players.

    The first five are the burn-in. Matches 7 to 11 are self-reported between the
    same teams, so the engine declines the fifth of them, match 11.
    """
    history = [engine_match(number, day=number) for number in range(1, 7)]
    repeats = [self_reported(number, day=number + 5) for number in range(7, 12)]
    others = [
        engine_match(12, day=20, a=(1, 3), b=(2, 4), games=((5, 11),)),
        engine_match(13, day=40, a=(1, 4), b=(2, 3), games=((11, 9),)),
    ]
    return [*history, *repeats, *others]


def wide_ledger() -> list[Match]:
    """The small ledger played by five groups of four, who never meet: 30 matches are scored.

    A report gives results from 20 scored matches on that the release does not call even. It calls
    two matches of each group even. Every mean is that of the small ledger.
    """
    return [
        replace(
            match,
            match_id=match_id(100 * group + number),
            team_a=_in_group(match.team_a, group),
            team_b=_in_group(match.team_b, group),
            confirmed_by=frozenset(_in_group(match.confirmed_by, group)),
        )
        for group in range(5)
        for number, match in enumerate(small_ledger(), start=1)
    ]


def _in_group(players: Iterable[str], group: int) -> tuple[str, ...]:
    return tuple(player(int(one[-4:]) + 10 * group) for one in players)


def cycle_of(ledger: Iterable[Match], plan: CyclePlan = NO_CANDIDATE) -> CycleData:
    return build_cycle_data(
        records_of(ledger), lock_date=LOCK, stop=STOP, cfg=CFG, plan=plan, wheel=None
    )
