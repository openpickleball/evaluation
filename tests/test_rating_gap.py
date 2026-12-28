# SPDX-License-Identifier: AGPL-3.0-or-later
"""The share of points at a gap of one point, against slower ways to work it out."""

import math
import random
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta
from itertools import product

import pytest
from open_engine import Config, GameFormat, Match, RatingFormat, ScoringType

from open_evaluation import rating_gap
from open_evaluation.intervals import Interval, two_way_interval
from open_evaluation.rating_gap import (
    Outcome,
    Usable,
    check_share,
    counted_matches,
    log_odds_per_point,
    main_share,
    read_gap,
    read_rule,
    reopens,
    share_at,
    strengths,
    usable_matches,
)

CFG = Config.published("v1")
START = date(2025, 1, 6)
FOUR = ("P01", "P02", "P03", "P04")


def curve(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def played(
    number: int,
    players: Sequence[str] = FOUR,
    games: tuple[tuple[int, int], ...] = ((11, 7),),
    night: int = 0,
    **changes: object,
) -> Match:
    first, second, third, fourth = players
    match = Match(
        match_id=f"m{number:04d}",
        team_a=(first, second),
        team_b=(third, fourth),
        games=games,
        played_on=START + timedelta(weeks=night),
        rating_format=RatingFormat.DOUBLES,
        sequence=number,
    )
    return replace(match, **changes)


def flat(matches: Sequence[Match]) -> dict[str, tuple[float, ...]]:
    return {one.match_id: (3.5,) * 4 for one in matches}


type League = tuple[list[Match], dict[str, float], dict[str, tuple[float, ...]]]


def league(seed: int = 3, count: int = 240, players: int = 24) -> League:
    """Matches of one to three games, estimates of most players, and ratings before each match."""
    rng = random.Random(seed)
    names = [f"P{at:02d}" for at in range(players)]
    level = {name: rng.gauss(3.8, 0.7) for name in names}
    estimates = {name: round(level[name] + rng.gauss(0, 0.4), 2) for name in names[: -players // 4]}
    matches, before = [], {}
    for number in range(count):
        four = rng.sample(names, 4)
        gap = (level[four[0]] + level[four[1]] - level[four[2]] - level[four[3]]) / 2
        games = []
        for _ in range(rng.choice((1, 1, 2, 3))):
            a = sum(rng.random() < curve(1.1 * gap) for _ in range(18))
            games.append((a, 18 - a) if a != 9 else (10, 8))
        matches.append(played(number, four, tuple(games), number // 12))
        before[f"m{number:04d}"] = tuple(
            3.5 + (level[p] - 3.8) / 2 + rng.gauss(0, 0.1) for p in four
        )
    return matches, estimates, before


def usable_of(found: League) -> list[Usable]:
    matches, estimates, before = found
    return usable_matches(matches, CFG, estimates, before)


# Which matches are read


def test_a_team_is_the_mean_of_the_estimates_it_has() -> None:
    matches = [played(at, night=at) for at in range(6)]
    before = {**flat(matches), "m0005": (4.0, 3.0, 3.25, 3.0)}
    (both,) = usable_matches(matches, CFG, {"P01": 5.0, "P02": 4.0, "P03": 3.0, "P04": 4.0}, before)
    assert (both.estimate_gap, both.rating_gap) == (4.5 - 3.5, 3.5 - 3.125)
    # A partner without an estimate changes nothing, and is not a player of level 0.
    (one,) = usable_matches(matches, CFG, {"P02": 4.0, "P03": 3.0}, before)
    assert (one.match, one.estimate_gap, one.rating_gap) == (matches[5], 1.0, 0.375)


@pytest.mark.parametrize("estimates", [{}, {"P01": 4.0, "P02": 4.0}, {"P03": 4.0}])
def test_each_team_needs_an_estimate(estimates: dict[str, float]) -> None:
    matches = [played(at, night=at) for at in range(8)]
    assert usable_matches(matches, CFG, estimates, flat(matches)) == []


def test_the_points_are_those_of_all_games() -> None:
    matches = [played(at, night=at) for at in range(5)]
    matches.append(played(5, games=((11, 4), (9, 11), (11, 8)), night=5))
    (one,) = usable_matches(matches, CFG, {"P01": 4.0, "P03": 3.0}, flat(matches))
    assert (one.won, one.points) == (31, 54)


def test_only_matches_after_the_burn_in_in_the_format_that_the_engine_counted() -> None:
    rally = GameFormat(scoring=ScoringType.RALLY)
    matches = [played(at, night=at) for at in range(10)]
    matches[6] = replace(matches[6], game_format=rally)
    before = flat(matches)
    del before["m0007"]  # the engine declined it
    ids = [one.match.match_id for one in usable_matches(matches, CFG, {"P01": 4, "P03": 3}, before)]
    assert ids == ["m0005", "m0008", "m0009"]
    # The burn-in counts for the check, but nothing else that is not usable does.
    counted = [one.match_id for one in counted_matches(reversed(matches), CFG, before)]
    assert counted == [f"m{at:04d}" for at in (0, 1, 2, 3, 4, 5, 8, 9)]


# The main calculation


def by_bisection(rows: Sequence[Usable]) -> float:
    """The log-odds of a point at an estimate gap of one point, without Newton's method."""

    def left(at: float) -> float:
        return sum(r.rating_gap * (r.won - r.points * curve(at * r.rating_gap)) for r in rows)

    low, high = -30.0, 30.0
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if left(middle) > 0 else (low, middle)
    slope = sum(r.estimate_gap * r.rating_gap for r in rows) / sum(r.rating_gap**2 for r in rows)
    return low / slope


def test_the_share_is_the_one_that_bisection_finds() -> None:
    rows = usable_of(league())
    assert len({row.points for row in rows}) > 1
    found = main_share(rows)
    assert found.estimate == pytest.approx(curve(by_bisection(rows)), abs=1e-12)
    assert 0.6 < found.estimate < 0.9


@pytest.mark.parametrize("seed", [3, 4])
def test_the_interval_is_that_of_leaving_out_one_match_at_a_time(seed: int) -> None:
    rows = usable_of(league(seed, 400))
    theta, count = by_bisection(rows), len(rows)
    # What theta loses without a match is about what the match adds to it.
    without = [by_bisection(rows[:at] + rows[at + 1 :]) for at in range(count)]
    values = [theta + count * (theta - one) for one in without]
    slow = two_way_interval(rows, values)
    found = main_share(rows)
    assert curve(slow.high) - curve(slow.low) > 0.05
    assert (found.low, found.high) == pytest.approx((curve(slow.low), curve(slow.high)), abs=0.003)


def test_what_the_matches_add_sums_to_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = usable_of(league())
    given = []

    def interval(matches: Sequence[Usable], values: Sequence[float]) -> Interval:
        given.extend(values)
        return two_way_interval(matches, values)

    monkeypatch.setattr(rating_gap, "two_way_interval", interval)
    main_share(rows)
    theta = by_bisection(rows)
    assert statistics.fmean(given) == pytest.approx(theta, abs=1e-10)
    assert statistics.pstdev(given) > 1


def made_row(estimate_gap: float, rating_gap: float, won: int, at: int = 0) -> Usable:
    return Usable(played(at, night=at), estimate_gap, rating_gap, won, 18)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [made_row(1, 0, 11, 0), made_row(1, 0, 11, 1)],  # no gap in the ratings
        [made_row(-1, 1, 11, 0), made_row(-1, 1, 10, 1)],  # the estimates run the other way
        [made_row(1, 1, 7, 0), made_row(1, 1, 8, 1)],  # and so do the points
        [made_row(1, 1, 9, 0), made_row(1, 1, 9, 1)],  # the ratings say nothing on points
        [made_row(1, 1, 18, 0), made_row(1, 1, 18, 1)],  # no finite answer
        [made_row(1, 1, 11, 3), made_row(1, 1, 12, 3)],  # one date
    ],
)
def test_there_can_be_no_result(rows: list[Usable]) -> None:
    assert main_share(rows) is None


def test_the_share_is_finite_at_any_log_odds() -> None:
    assert [share_at(x) for x in (-1e4, 0, 1e4)] == [0, 0.5, 1]
    assert share_at(1.1) == pytest.approx(curve(1.1))


def test_the_log_odds_can_count_each_match_the_same() -> None:
    # Two matches, of 10 and 30 points, in which the stronger team wins 6 and 24.
    gaps, won, points = (1.0, 1.0), (6, 24), (10, 30)
    assert curve(log_odds_per_point(gaps, won, points)) == pytest.approx(30 / 40)
    shares = [a / n for a, n in zip(won, points, strict=True)]
    assert curve(log_odds_per_point(gaps, shares, (1, 1))) == pytest.approx((0.6 + 0.8) / 2)


# The check


def solved(rows: Sequence[Sequence[float]], right: Sequence[float]) -> list[float]:
    """The solution of a small linear system by elimination."""
    table = [[*row, value] for row, value in zip(rows, right, strict=True)]
    size = len(table)
    for at in range(size):
        best = max(range(at, size), key=lambda row: abs(table[row][at]))
        table[at], table[best] = table[best], table[at]
        for row in range(size):
            if row != at:
                factor = table[row][at] / table[at][at]
                table[row] = [x - factor * y for x, y in zip(table[row], table[at], strict=True)]
    return [table[at][size] / table[at][at] for at in range(size)]


def slow_strengths(matches: Sequence[Match]) -> dict[str, float]:
    """The strengths by Newton's method with the whole matrix."""
    names = sorted({player for one in matches for player in (*one.team_a, *one.team_b)})
    found = dict.fromkeys(names, 0.0)
    for _ in range(30):
        slope = [-0.001 * found[name] for name in names]
        bend = [[0.001 * (row == column) for column in names] for row in names]
        for one in matches:
            signs = {**dict.fromkeys(one.team_a, 0.5), **dict.fromkeys(one.team_b, -0.5)}
            a = sum(game[0] for game in one.games)
            total = a + sum(game[1] for game in one.games)
            chance = curve(sum(sign * found[name] for name, sign in signs.items()))
            for name, sign in signs.items():
                slope[names.index(name)] += sign * (a - total * chance)
                for other, weight in signs.items():
                    bend[names.index(name)][names.index(other)] += (
                        sign * weight * total * chance * (1 - chance)
                    )
        for name, step in zip(names, solved(bend, slope), strict=True):
            found[name] += step
    return found


def test_the_strengths_are_those_of_a_direct_solve() -> None:
    matches, _, _ = league(count=60, players=12)
    assert strengths(matches) == pytest.approx(slow_strengths(matches), abs=1e-7)


def test_a_player_who_wins_every_point_has_a_finite_strength() -> None:
    matches = [played(at, games=((11, 0),), night=at) for at in range(40)]
    found = strengths(matches)
    assert found == pytest.approx(slow_strengths(matches), abs=1e-7)
    assert 1 < found["P01"] < 20


def slow_check(matches: Sequence[Match], estimates: Mapping[str, float]) -> float:
    days = sorted({one.played_on for one in matches})
    halves = [[one for one in matches if days.index(one.played_on) % 2 == at] for at in (0, 1)]
    counts = [
        {name: sum(name in one.team_a + one.team_b for one in half) for name in estimates}
        for half in halves
    ]
    players = [
        name
        for name in estimates
        if counts[0][name] + counts[1][name] >= 10 and min(half[name] for half in counts) >= 4
    ]
    assert 2 < len(players) < len(estimates)
    columns = [estimates, *(slow_strengths(half) for half in halves)]
    means = [statistics.fmean(column[name] for name in players) for column in columns]
    e, one, two = (
        [column[name] - mean for name in players]
        for column, mean in zip(columns, means, strict=True)
    )
    over = sum(x * y for x, y in zip(one, two, strict=True))
    under = sum(x * (y + z) / 2 for x, y, z in zip(e, one, two, strict=True))
    return curve(over / under)


@pytest.mark.parametrize("seed", [2, 5])
def test_the_check_is_the_one_worked_out_by_hand(seed: int) -> None:
    # So few matches that some players have too few in all, or in one half.
    matches, estimates, _ = league(seed, count=66, players=24)
    assert check_share(matches, estimates) == pytest.approx(slow_check(matches, estimates))


def test_the_dates_and_not_the_weeks_are_split() -> None:
    matches, estimates, _ = league(count=120)
    # The same dates in the same order, all an even number of weeks apart.
    spread = [
        replace(one, played_on=START + 2 * (one.played_on - START), match_id=f"x{at:04d}")
        for at, one in enumerate(matches)
    ]
    assert check_share(spread, estimates) == check_share(matches, estimates)


def test_the_check_has_no_result_without_a_sum_above_0() -> None:
    matches, estimates, _ = league(count=240)
    assert check_share(matches, estimates) is not None
    assert check_share([], estimates) is None
    assert check_share(matches, {}) is None
    assert check_share(matches, dict.fromkeys(estimates, 4.0)) is None
    assert check_share(matches, {name: 8 - value for name, value in estimates.items()}) is None
    # The second half of the dates runs against the first.
    days = sorted({one.played_on for one in matches})
    against = [
        replace(one, games=tuple((b, a) for a, b in one.games))
        if days.index(one.played_on) % 2
        else one
        for one in matches
    ]
    assert check_share(against, estimates) is None


# The rule


def read(
    players: int = 400,
    usable: int = 2500,
    ends: tuple[float, float] | None = (0.70, 0.78),
    check: float | None = 0.74,
    estimate: float = 0.74,
) -> Outcome:
    main = None if ends is None else Interval(estimate, *ends)
    return read_rule(players, usable, main, check)


@pytest.mark.parametrize(
    "found, outcome",
    [
        (read(), "no large miss found"),
        (read(players=399), "not enough data"),
        (read(usable=2499), "not enough data"),
        (read(ends=None), "not enough data"),
        (read(ends=(0.68, 0.80)), "no large miss found"),
        (read(ends=(0.6799, 0.80)), "not enough data"),
        (read(check=None), "the calculations disagree"),
        (read(estimate=0.80, check=0.72), "no large miss found"),
        (read(estimate=0.72, check=0.80), "no large miss found"),
        (read(estimate=0.80, check=0.7199), "the calculations disagree"),
        (read(estimate=0.72, check=0.8001), "the calculations disagree"),
        (read(ends=(0.79, 0.85), estimate=0.82, check=0.82), "no large miss found"),
        (read(ends=(0.7901, 0.85), estimate=0.82, check=0.82), "above the range"),
        (read(ends=(0.60, 0.69), estimate=0.65, check=0.65), "no large miss found"),
        (read(ends=(0.60, 0.6899), estimate=0.65, check=0.65), "below the range"),
        # The first that applies.
        (read(players=399, check=None), "not enough data"),
        (read(ends=(0.80, 0.93), estimate=0.86, check=0.86), "not enough data"),
        (read(ends=(0.80, 0.90), estimate=0.85, check=0.70), "the calculations disagree"),
        (read(ends=(0.60, 0.68), estimate=0.64, check=None), "the calculations disagree"),
    ],
)
def test_the_rule_at_every_edge(found: Outcome, outcome: str) -> None:
    assert found == outcome


def test_only_the_same_side_twice_reopens() -> None:
    reopening = {pair for pair in product(Outcome, repeat=2) if reopens(*pair)}
    assert reopening == {(Outcome.ABOVE, Outcome.ABOVE), (Outcome.BELOW, Outcome.BELOW)}
    assert len(Outcome) == 5


def test_a_reading_holds_what_the_rule_read() -> None:
    matches, estimates, before = league()
    # One player with an estimate has only nine counted matches.
    few = [one for one in matches if "P00" in one.team_a + one.team_b][9:]
    kept = [one for one in matches if one not in few]
    found = read_gap(kept, CFG, estimates, before)
    rows = usable_matches(kept, CFG, estimates, before)
    assert found.players == len(estimates) - 1
    assert found.usable == len(rows) > 50
    assert found.main == main_share(rows)
    assert found.check == check_share(counted_matches(kept, CFG, before), estimates)
    assert found.outcome is Outcome.NOT_ENOUGH


@pytest.mark.parametrize("off, outcome", [(0.0, Outcome.ABOVE), (0.09, Outcome.DISAGREE)])
def test_a_reading_hears_the_check(
    off: float, outcome: Outcome, monkeypatch: pytest.MonkeyPatch
) -> None:
    def answer(value: object) -> Callable[..., object]:
        return lambda *args: value

    monkeypatch.setattr(rating_gap, "LEAST_PLAYERS", 1)
    monkeypatch.setattr(rating_gap, "LEAST_USABLE", 1)
    monkeypatch.setattr(rating_gap, "main_share", answer(Interval(0.85, 0.81, 0.89)))
    monkeypatch.setattr(rating_gap, "check_share", answer(0.85 - off))
    matches, estimates, before = league()
    assert read_gap(matches, CFG, estimates, before).outcome is outcome


def test_the_order_of_the_ledger_changes_nothing() -> None:
    matches, estimates, before = league()
    mixed = random.Random(1).sample(matches, len(matches))
    swapped = dict(reversed(estimates.items()))
    assert read_gap(mixed, CFG, swapped, before) == read_gap(matches, CFG, estimates, before)
