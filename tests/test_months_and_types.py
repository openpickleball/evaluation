# SPDX-License-Identifier: AGPL-3.0-or-later
"""The months and the match types divide the same matches, and must not give away a few.

METHOD.md, section 11, asks for the results by match type, so only a month is withheld.
"""

import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import Match, MatchType

from conftest import engine_match
from open_evaluation import information
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.information import Information
from score_data import CFG, LOCK, NO_CANDIDATE, STOP, records_of
from set_algebra import few_apart
from test_hidden_groups import of_table, shown_groups
from test_information import informed

# The engine declines repeats of a self-reported match, so there are none here.
KINDS = TOURNAMENT, LEAGUE, CLUB = list(MatchType)[:3]
MONTHS = {"2027-03": 11, "2027-04": 31, "2027-05": 62}  # a day in each, after the lock
type Grid = Mapping[tuple[MatchType, str], int]


def built(ledger: list[Match]) -> CycleData:
    """The cycle as score builds it, with the pinned engine and its own predictions."""
    return build_cycle_data(
        records_of(ledger),
        lock_date=LOCK,
        stop=STOP + timedelta(days=40),
        cfg=CFG,
        plan=NO_CANDIDATE,
        wheel=None,
    )


def played(grid: Grid) -> list[Match]:
    history = [engine_match(number, day=-50 + number) for number in range(5)]
    return history + [
        engine_match(100 * (place + 1) + number, day=MONTHS[month] + number % 8, match_type=kind)
        for place, ((kind, month), count) in enumerate(grid.items())
        for number in range(count)
    ]


def sums(found: Information, table: str) -> dict[str, tuple[int, float]]:
    return {
        one.group: (one.estimate.matches, one.estimate.value * one.estimate.matches)
        for one in of_table(found, table)
        if one.measure == "brier" and one.estimate.value is not None
    }


def test_five_league_matches_do_not_follow_from_a_month_of_tournaments() -> None:
    grid = {(LEAGUE, "2027-03"): 40, (TOURNAMENT, "2027-04"): 25, (LEAGUE, "2027-04"): 5}
    data = built(played(grid))
    assert len(data.scored) == 70
    found = informed(data)
    kinds, months = sums(found, "match_type"), sums(found, "month")
    assert set(kinds) == {TOURNAMENT.value, LEAGUE.value}
    if "2027-04" in months:
        five = [
            match
            for match in data.scored
            if match.match_type is LEAGUE and f"{match.played_on:%Y-%m}" == "2027-04"
        ]
        errors = [(data.locked[match.match_id].win_probability - 1) ** 2 for match in five]
        left = [a - b for a, b in zip(months["2027-04"], kinds[TOURNAMENT.value], strict=True)]
        assert left != pytest.approx([5, sum(errors)]), "the five matches were worked out"
    assert months == {}
    measures = of_table(found, "month")
    assert all(one.withheld for one in measures)
    assert {one.group: one.estimate.matches for one in measures} == {"2027-03": 40, "2027-04": 30}


POOL = built(played({(kind, month): 45 for kind in KINDS for month in MONTHS}))


@pytest.fixture
def no_replays(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the replays give has no part in this, and they take nearly all the time."""
    ratings = information.weekly_ratings(POOL.ledger[:5], CFG)
    monkeypatch.setattr(information, "weekly_ratings", lambda *_: ratings)
    monkeypatch.setattr(information, "trajectories", lambda *_: {})
    chances = dict.fromkeys(POOL.locked, 0.6)
    monkeypatch.setattr(information, "frozen_chances", lambda *_: chances)


def scored(grid: Grid) -> CycleData:
    """A cycle with so many scored matches of each type in each month."""
    left = Counter(grid)
    chosen = []
    for match in POOL.scored:
        cell = match.match_type, f"{match.played_on:%Y-%m}"
        if left[cell] > 0:
            left[cell] -= 1
            chosen.append(match)
    assert not left.total()
    return replace(POOL, scored=tuple(chosen), eligible_window=tuple(chosen))


def published(data: CycleData, found: Information) -> list[frozenset[str]]:
    kinds, months = (shown_groups(of_table(found, one)) for one in ("match_type", "month"))
    sets = [{match.match_id for match in data.scored}]
    sets += [{m.match_id for m in data.scored if m.match_type.value == kind} for kind in kinds]
    sets += [
        {m.match_id for m in data.scored if f"{m.played_on:%Y-%m}" == month} for month in months
    ]
    return [frozenset(one) for one in sets if one]


@pytest.mark.usefixtures("no_replays")
def test_no_combination_of_months_and_types_gives_away_a_few_matches() -> None:
    rng = random.Random(9)
    shown, leaks = Counter(), []
    for _ in range(250):
        grid = {
            (kind, month): rng.choice((0, 0, 0, 0, 3, 8, 19, 20, 25, 30, 45, 45))
            for kind in KINDS
            for month in MONTHS
        }
        if sum(grid.values()) < 20:
            continue
        data = scored(grid)
        found = informed(data)
        shown[len(shown_groups(of_table(found, "month")))] += 1
        apart = few_apart(published(data, found))
        if apart is not None:
            leaks.append((apart, grid))
    assert min(shown[1], shown[2], shown[3]) >= 5, shown
    assert not leaks, f"{len(leaks)} of {shown.total()}, the first of {leaks[0]}"


@pytest.mark.usefixtures("no_replays")
def test_only_as_many_months_are_withheld_as_it_takes() -> None:
    # April alone would follow from the total. May is the smaller of the other two.
    grid = {
        (LEAGUE, "2027-03"): 45,
        (CLUB, "2027-03"): 30,
        (TOURNAMENT, "2027-04"): 25,
        (LEAGUE, "2027-04"): 5,
        (LEAGUE, "2027-05"): 40,
        (CLUB, "2027-05"): 30,
    }
    measures = of_table(informed(scored(grid)), "month")
    assert {one.group for one in measures if one.withheld} == {"2027-04", "2027-05"}


@pytest.mark.usefixtures("no_replays")
def test_months_that_give_nothing_away_are_all_shown() -> None:
    grid = {(kind, month): 20 for kind in (LEAGUE, TOURNAMENT) for month in MONTHS}
    assert shown_groups(of_table(informed(scored(grid)), "month")) == set(MONTHS)
