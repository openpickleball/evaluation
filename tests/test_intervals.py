# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import random
import statistics
import subprocess
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from open_evaluation.intervals import (
    RESAMPLES,
    Interval,
    IntervalError,
    date_interval,
    percentile,
    two_way_interval,
)

type IntervalFunction = Callable[..., Interval]

INTERVALS = [two_way_interval, date_interval]


@dataclass(frozen=True)
class Played:
    match_id: str
    played_on: date
    players: tuple[str, ...]


def season(days: int = 20, a_day: int = 6) -> tuple[list[Played], list[float]]:
    """Matches of four out of 30 players, with values that depend on the day and the players."""
    rng = random.Random(7)
    strength = [rng.gauss(0, 0.2) for _ in range(30)]
    matches, values = [], []
    for day in range(days):
        day_effect = rng.gauss(0, 0.1)
        for court in range(a_day):
            four = rng.sample(range(30), 4)
            matches.append(
                Played(
                    f"m{day:02d}-{court}",
                    date(2027, 3, 1) + timedelta(days=day),
                    tuple(f"p{number:02d}" for number in four),
                )
            )
            values.append(sum(strength[p] for p in four) + day_effect + rng.gauss(0, 0.3))
    return matches, values


def two_matches(first: float, second: float) -> tuple[list[Played], list[float]]:
    days = date(2027, 3, 1), date(2027, 3, 2)
    return [
        Played("m1", days[0], ("p1", "p2", "p3", "p4")),
        Played("m2", days[1], ("p1", "p2", "p3", "p4")),
    ], [first, second]


def same_four(matches: list[Played]) -> list[Played]:
    return [replace(match, players=("p1", "p2", "p3", "p4")) for match in matches]


def test_two_dates_by_hand() -> None:
    # A resample holds both dates half the time and each date twice a quarter of the time. So its
    # mean is 0, 0.5 or 1, and the middle 95% would reach both ends: the values of single dates.
    with pytest.raises(IntervalError, match="on 3 dates or fewer"):
        date_interval(*two_matches(0.0, 1.0))
    # Every player is in both matches, so the players add nothing to the weights.
    with pytest.raises(IntervalError, match="same players in every match on 3 dates or fewer"):
        two_way_interval(*two_matches(0.0, 1.0))


@pytest.mark.parametrize("days", [2, 3])
def test_so_few_dates_have_no_interval_that_gives_single_dates(days: int) -> None:
    matches, values = season(days=days)
    with pytest.raises(IntervalError, match="on 3 dates or fewer"):
        date_interval(matches, values)
    with pytest.raises(IntervalError, match="same players in every match on 3 dates or fewer"):
        two_way_interval(same_four(matches), values)
    # One other player in one match is enough for the players to count.
    other = [replace(matches[0], players=("p1", "p2", "p3", "p5")), *same_four(matches[1:])]
    assert two_way_interval(other, values).low < two_way_interval(other, values).high


def test_the_other_intervals_keep_their_numbers() -> None:
    """These are the numbers from before the rule on single dates, to the last digit."""
    matches, values = season(days=3)
    mean = 0.004000125035608045
    assert two_way_interval(matches, values) == Interval(
        mean, -0.5044687791452944, 0.48140364000187513
    )
    matches, values = season(days=4)
    mean = 0.024002749252191296
    assert date_interval(matches, values) == Interval(
        mean, -0.1461393174158067, 0.16063167126000127
    )
    assert two_way_interval(matches, values) == Interval(
        mean, -0.40122849423623014, 0.41549771637593047
    )
    assert two_way_interval(same_four(matches), values) == Interval(
        mean, -0.14613931741580674, 0.16063167126000127
    )


@pytest.mark.parametrize("interval", INTERVALS)
def test_the_estimate_is_the_mean(interval: IntervalFunction) -> None:
    matches, values = season()
    found = interval(matches, values)
    assert found.estimate == pytest.approx(statistics.fmean(values))
    assert found.low < found.estimate < found.high


def test_the_two_way_width_follows_its_variance() -> None:
    matches, values = season()
    mean = statistics.fmean(values)
    sums: dict[object, float] = defaultdict(float)
    for match, value in zip(matches, values, strict=True):
        for cluster in (match.played_on, *match.players):
            sums[cluster] += value - mean
    # A cluster is drawn about Poisson(1) times, which has variance 1.
    sd = sum(total**2 for total in sums.values()) ** 0.5 / len(matches)
    found = two_way_interval(matches, values)
    assert found.high - found.low == pytest.approx(2 * 1.96 * sd, rel=0.1)
    by_date = date_interval(matches, values)
    assert found.high - found.low > by_date.high - by_date.low


@pytest.mark.parametrize("interval", INTERVALS)
def test_the_order_of_the_matches_and_players_does_not_matter(interval: IntervalFunction) -> None:
    matches, values = season()
    pairs = list(zip(matches, values, strict=True))
    random.Random(1).shuffle(pairs)
    shuffled = [replace(match, players=match.players[::-1]) for match, _ in pairs]
    assert interval(shuffled, [value for _, value in pairs]) == interval(matches, values)


def test_the_hash_seed_does_not_matter() -> None:
    code = (
        "from test_intervals import *\n"
        "matches, values = season(8)\n"
        "print(two_way_interval(matches, values), date_interval(matches, values))"
    )
    printed = [
        subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).parent,
            env=os.environ | {"PYTHONHASHSEED": hash_seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for hash_seed in ("0", "1")
    ]
    assert printed[0] == printed[1] != ""


@pytest.mark.parametrize("interval", INTERVALS)
def test_the_number_of_resamples_is_the_methods_unless_it_is_given(
    interval: IntervalFunction,
) -> None:
    matches, values = season()
    assert RESAMPLES == 2000
    assert interval(matches, values, RESAMPLES) == interval(matches, values)
    # One resample has one mean, which is then both ends.
    alone = interval(matches, values, 1)
    assert alone.low == alone.high
    assert interval(matches, values, resamples=50) != interval(matches, values)


@pytest.mark.parametrize("interval", INTERVALS)
def test_one_date_cannot_be_resampled(interval: IntervalFunction) -> None:
    matches, values = season(days=1)
    with pytest.raises(IntervalError, match="2 dates"):
        interval(matches, values)
    with pytest.raises(IntervalError, match="2 dates"):
        interval([], [])


def test_one_player_cannot_be_resampled() -> None:
    matches, values = two_matches(0.0, 1.0)
    alone = [replace(match, players=("p1",)) for match in matches]
    with pytest.raises(IntervalError, match="2 players"):
        two_way_interval(alone, values)


@pytest.mark.parametrize("players", [("p1", "p2"), ("p1", "p2", "p3", "p3"), ()])
def test_matches_need_the_same_number_of_players(players: tuple[str, ...]) -> None:
    (first, second), values = two_matches(0.0, 1.0)
    with pytest.raises(IntervalError, match="same number of players"):
        two_way_interval([first, replace(second, players=players)], values)


@pytest.mark.parametrize("interval", INTERVALS)
def test_every_match_needs_a_value(interval: IntervalFunction) -> None:
    matches, values = season()
    with pytest.raises(ValueError):
        interval(matches, values[1:])


def test_a_percentile_lies_between_the_two_values_around_it() -> None:
    assert percentile([1.0, 2.0, 4.0], 0.75) == 3.0
    assert percentile([1.0, 2.0, 4.0], 1) == 4.0
    assert percentile([5.0], 0.1) == 5.0
