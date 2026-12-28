# SPDX-License-Identifier: AGPL-3.0-or-later
"""No public file has an interval that tells the result of a single match (METHOD.md, section 7).

The seed, the dates and the line-ups are known, so a reader can draw the resamples again. The
reader takes every split of the wins over the dates that gives the public mean, and works out both
ends of both intervals for each. When only one result of the single match leads to ends that a
file has, the file gives the result away. On 4 dates or more this still works, also when all the
other dates have several matches.

The files are those that a real score commits. The arithmetic here is that of the attacker,
and has no part of the package in it.
"""

import csv
import io
import json
import math
import random
import re
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

import numpy as np
import pytest
from open_engine import Match

import segment_data
from conftest import DAY, git, player
from few_matches import SEED
from open_evaluation import intervals, score, segments
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring
from segment_data import Played, cycle, many_submitters
from test_score_candidate import parameters_template

__all__ = ["parameters_template"]  # a fixture

RESAMPLES = 400
# How many matches each date has. The last date has the single match.
SIZES = {
    "4 dates": (8, 8, 8, 1),
    "5 dates": (5, 5, 5, 5, 1),
    "7 dates": (4, 4, 4, 4, 4, 4, 1),
    "12 dates": (2,) * 11 + (1,),
}
# Of every match, so that a public mean gives how many were won in all and not which ones.
CHANCES = {"locked": 0.7, "candidate": 0.6, "default": 0.55}
INTERVALS = ("two_way", "by_date")
# Every file that has an interval of these cycles when there is no limit.
FILES = (
    *("rows.csv", "differences.csv", "information.csv", "reliability.csv", "segments.csv"),
    *("report.md", "score.json"),
)

type Ends = tuple[float, float]


# The cycles, and what a score makes public of them.


def small_cycle(sizes: Sequence[int], result: int) -> CycleData:
    """One foursome on each date. Team A won the single match when the result is 1."""
    days = [day for day, size in enumerate(sizes) for _ in range(size)]
    played = [
        Played(day=12 + day, won=n % 5 > 1, chance=0.7, candidate=0.6, default=0.55)
        for n, day in enumerate(days)
    ]
    played[-1] = replace(played[-1], won=bool(result))
    original = segment_data._match

    def on_its_date(number: int, one: Played) -> Match:
        a, b, c, d = map(player, foursome(days[number]))
        return replace(original(number, one), team_a=(a, b), team_b=(c, d))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(segment_data, "GROUPS", len(sizes))
        patch.setattr(segment_data, "_match", on_its_date)
        data = many_submitters(cycle(played))
    ratings = {form: {} for form in ("doubles", "singles")}
    return replace(
        data,
        locked_version="1.1.0",
        candidate_settings=without_labels(data.cfg.to_dict()),
        locked_ratings=ratings,
        candidate_ratings=ratings,
    )


def foursome(date: int) -> tuple[int, ...]:
    return tuple(4 * date + place for place in range(1, 5))


type Publish = Callable[[CycleData], dict[str, str]]


@pytest.fixture
def publish(
    parameters_template: ScorePlace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_flush: None,
) -> Publish:
    """Score a cycle with this data, and read the public folder of the commit that it makes."""
    monkeypatch.setattr(segments, "RESAMPLES", RESAMPLES)

    def published(data: CycleData) -> dict[str, str]:
        place = copy_scoring(parameters_template, tmp_path / str(len([*tmp_path.iterdir()])))
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(
                score, "build_cycle_data", lambda *args, **given: replace(data, plan=given["plan"])
            )
            commit = place.score(resamples=RESAMPLES).commit
        names = git(place.repo, "ls-tree", "--name-only", commit, "cycles/01/").splitlines()
        return {Path(name).name: git(place.repo, "show", f"{commit}:{name}") for name in names}

    return published


# What a reader can work out.


@cache
def weights(dates: int) -> tuple[np.ndarray, np.ndarray]:
    """How often each resample has each date, and how much more or less often in the two-way one."""
    rng, by_date = random.Random(SEED), np.zeros((RESAMPLES, dates))
    for row in by_date:
        for _ in range(dates):
            row[rng.randrange(dates)] += 1
    rng, two_way = random.Random(SEED), np.zeros((RESAMPLES, dates))
    people = [one for date in range(dates) for one in foursome(date)]
    for row in two_way:
        for _ in range(dates):
            row[rng.randrange(dates)] += 1
        for _ in people:
            row[rng.randrange(len(people)) // 4] += 1
    return by_date, two_way - 5  # one for the date and one for each of its four players


@cache
def ends_by_result(sizes: tuple[int, ...], total: int) -> dict[str, dict[int, np.ndarray]]:
    """The ends of the share won, by interval and by result of the single match.

    There is one row for each split of the wins over the dates.
    """
    grid = np.meshgrid(*(np.arange(size + 1) for size in sizes), indexing="ij")
    splits = np.stack([axis.ravel() for axis in grid], axis=1)
    splits = splits[splits.sum(axis=1) == total]
    by_date, two_way = weights(len(sizes))
    many, mean = sum(sizes), total / sum(sizes)
    found: dict[str, dict[int, np.ndarray]] = {kind: {} for kind in INTERVALS}
    for result in (0, 1):
        wins = splits[splits[:, -1] == result].astype(float)
        means = {
            "by_date": (wins @ by_date.T) / (by_date @ np.array(sizes)),
            "two_way": mean + ((wins - mean * np.array(sizes)) @ two_way.T) / many,
        }
        for kind, one in means.items():
            found[kind][result] = np.unique(np.percentile(one, (2.5, 97.5), axis=1).T, axis=0)
    return found


def measures() -> dict[str, tuple[float, float]]:
    """What a match adds to the mean of each measure when team A lost, and when it won."""
    found = {}
    for side, p in CHANCES.items():
        found[f"{side} brier"] = (p**2, (p - 1) ** 2)
        found[f"{side} log_loss"] = (-math.log(1 - p), -math.log(p))
        found[f"{side} accuracy"] = (0.0, 1.0)
    for one, other in (("locked", "candidate"), ("default", "locked")):
        for name in ("brier", "log_loss"):
            first, second = found[f"{one} {name}"], found[f"{other} {name}"]
            found[f"{one} less {other} {name}"] = (first[0] - second[0], first[1] - second[1])
    return found


@dataclass(frozen=True)
class Given:
    """Two numbers of a public file that can be the ends of an interval."""

    place: str
    ends: Ends
    digits: int


def given_in(files: Mapping[str, str]) -> Iterator[Given]:
    """Every interval of the CSV files, the report and score.json."""
    for name, text in files.items():
        if name.endswith(".csv"):
            for line in csv.DictReader(io.StringIO(text)):
                for kind in INTERVALS:
                    low, high = (line.get(f"{kind}_{end}") for end in ("low", "high"))
                    if low and high:
                        yield Given(name, (float(low), float(high)), 9)
    number = r"([+-]?\d+\.\d{4})"
    for low, high in re.findall(rf"\[{number}, {number}\]", files["report.md"]):
        yield Given("report.md", (float(low), float(high)), 4)
    for criterion in json.loads(files["score.json"])["criteria"]:
        for bound in criterion.values():
            if isinstance(bound, Mapping):
                yield Given("score.json", (bound["low"], bound["high"]), 9)


def told(files: Mapping[str, str], sizes: tuple[int, ...], total: int) -> dict[str, set[int]]:
    """By file, the results of the single match that an interval of it leaves as the only one."""
    found: dict[str, set[int]] = defaultdict(set)
    known = ends_by_result(sizes, total)
    for given in set(given_in(files)):
        near = 0.5 * 10**-given.digits + 1e-9
        for lost, won in measures().values():
            for by_result in known.values():
                fits = set()
                for result, rows in by_result.items():
                    ends = np.sort(lost + (won - lost) * rows, axis=1)
                    if (np.abs(ends - np.array(given.ends)) <= near).all(axis=1).any():
                        fits.add(result)
                if len(fits) == 1:
                    found[given.place] |= fits
    return dict(found)


def wins(data: CycleData) -> int:
    return sum(match.games[0][0] > match.games[0][1] for match in data.scored)


# The attack.


@pytest.mark.parametrize("result", [0, 1])
@pytest.mark.parametrize("sizes", SIZES.values(), ids=SIZES)
def test_no_public_file_tells_the_result_of_a_single_match(
    sizes: tuple[int, ...], result: int, publish: Publish
) -> None:
    data = small_cycle(sizes, result)
    assert len({(match.played_on - DAY).days for match in data.scored}) == len(sizes)
    files = publish(data)
    assert told(files, sizes, wins(data)) == {}
    # Not even an interval that this attack cannot use.
    assert sorted({one.place for one in given_in(files)}) == []
    # The means and the counts stay.
    rows = [*csv.DictReader(io.StringIO(files["rows.csv"]))]
    assert {row["matches"] for row in rows} == {str(sum(sizes))}
    assert all(row["value"] for row in rows)


@pytest.mark.parametrize("result", [0, 1])
@pytest.mark.parametrize("dates", ["4 dates", "5 dates"])
def test_without_the_limit_the_attack_finds_the_real_result(
    dates: str, result: int, publish: Publish, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The limit has this name since issue #63. Before it, there was none above 3 dates.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4, raising=False)
    data = small_cycle(SIZES[dates], result)
    found = told(publish(data), SIZES[dates], wins(data))
    assert found == dict.fromkeys(FILES, {result})
