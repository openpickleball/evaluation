# SPDX-License-Identifier: AGPL-3.0-or-later
"""No public file gives the numbers of a single date by the ends of an interval (METHOD.md, 7).

On 2 or 3 dates, the ends of a date interval are the means of single dates. When the same four
players are in every match, those of a two-way interval give them too. So a date with few matches
beside a larger one would be public. The cycles here have such dates. The test works out what
each date would give on its own, and looks for it in every cell of the published files.
"""

import csv
import io
import math
import random
from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import permutations

import pytest
from open_engine import Match, MatchType

import few_matches
import segment_data
from few_matches import Published, Publisher, brier, log_loss
from lopsided_data import Teams, lopsided_cycle, rate_teams
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from score_repo import ScorePlace, copy_scoring
from segment_data import Played, club, cycle, many_submitters

RESAMPLES = 1000  # enough for the ends to be those of single dates, also on three
SIDES = ("locked", "candidate", "default")
TOURNAMENT = MatchType.TOURNAMENT


# The cycles.


@dataclass(frozen=True)
class Case:
    """The matches of a window. same_four says that the same players are in all of them."""

    played: Sequence[Played]
    same_four: bool = False


def some(day: int, many: int, **chosen: object) -> list[Played]:
    return [Played(day=day, won=n % 5 > 0, **chosen) for n in range(many)]


# April begins on day 31.
CASES = {
    # The example of the issue: a month with one match on a date and twenty on another.
    "month": Case([*some(12, 60), *some(20, 60), *some(28, 60), *some(32, 1), *some(35, 20)]),
    "match type": Case(
        [
            *[one for day in (11, 14, 26, 28) for one in some(day, 60)],
            *some(12, 30, kind=TOURNAMENT),
            *some(20, 20, kind=TOURNAMENT),
            *some(27, 2, kind=TOURNAMENT),
        ]
    ),
    "scored set on two dates": Case([*some(12, 60), *some(20, 1)]),
    "scored set on three dates": Case(
        [
            *some(12, 40),
            *some(12, 30, kind=TOURNAMENT, club=club(1)),
            *some(20, 30, club=club(1)),
            *some(27, 2, kind=TOURNAMENT),
        ]
    ),
    "same four players on two dates": Case([*some(12, 1), *some(20, 20)], same_four=True),
    "same four players on three dates": Case(
        [*some(12, 30), *some(20, 20), *some(27, 2)], same_four=True
    ),
}


def built(case: Case, *, candidate: bool) -> CycleData:
    """The cycle, in which no two matches have the same chances."""
    with pytest.MonkeyPatch.context() as patch:
        if case.same_four:
            patch.setattr(segment_data, "GROUPS", 1)
        data = cycle(case.played, "parameter-set" if candidate else "none")
    data, rng = many_submitters(data), random.Random(1)
    sides = {
        side: {
            name: Prediction(name, rng.uniform(0.3, 0.7), rng.uniform(0.1, 0.9))
            for name in getattr(data, side)
        }
        for side in SIDES
        if getattr(data, side) is not None
    }
    data = replace(data, **sides)
    if not candidate:
        return data
    ratings = {form: {} for form in ("doubles", "singles")}
    return replace(
        data,
        locked_version="1.1.0",
        candidate_settings=without_labels(data.cfg.to_dict()),
        locked_ratings=ratings,
        candidate_ratings=ratings,
    )


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        made = Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("single")))
        patch.setattr(few_matches, "FEW", RESAMPLES)
        yield made


# What a date gives on its own, by the definitions of METHOD.md.


def share_of(match: Match) -> float:
    return sum(a for a, _ in match.games) / sum(a + b for a, b in match.games)


def values_of(data: CycleData, matches: Collection[Match]) -> dict[str, list[float]]:
    """The values of each match, by measure. Those of an accuracy are too alike to look for."""
    found: dict[str, list[float]] = {}
    for side in SIDES:
        own: Mapping[str, Prediction] = getattr(data, side) or {}
        if not own:
            continue
        pairs = [(match, own[match.match_id]) for match in matches]
        found[f"{side} brier"] = [brier(match, one.win_probability) for match, one in pairs]
        found[f"{side} log_loss"] = [log_loss(match, one.win_probability) for match, one in pairs]
        errors = [share_of(match) - one.expected for match, one in pairs]
        found[f"{side} share_mae"] = [abs(error) for error in errors]
        found[f"{side} favourite_bias"] = [
            error if one.expected >= 0.5 else -error
            for error, (_, one) in zip(errors, pairs, strict=True)
        ]
    measures = {name.split()[1] for name in found}
    for one, other in permutations({name.split()[0] for name in found}, 2):
        for measure in measures:
            both = zip(found[f"{one} {measure}"], found[f"{other} {measure}"], strict=True)
            found[f"{one} less {other} {measure}"] = [a - b for a, b in both]
    return found


def sets_of(data: CycleData, played: Sequence[Played]) -> dict[str, list[Match]]:
    """The scored set and its months, match types and clubs."""
    found = defaultdict(list)
    for match in data.scored:
        own = segment_data.match_of(played, match.match_id)
        for name in ("scored set", f"{match.played_on:%Y-%m}", own.kind.value, own.club or "none"):
            found[name].append(match)
    return found


def secrets(data: CycleData, played: Sequence[Played]) -> dict[str, float]:
    """What the ends of an interval would give of the dates of each set with a small date.

    A large date is here too, because the mean of the set less it is that of the small one.
    """
    found = {}
    for name, matches in sets_of(data, played).items():
        dates: defaultdict[date, list[int]] = defaultdict(list)
        for place, match in enumerate(matches):
            dates[match.played_on].append(place)
        if not 2 <= len(dates) <= 3 or min(map(len, dates.values())) >= 20:
            continue
        for measure, values in values_of(data, matches).items():
            mean = math.fsum(values) / len(values)
            for day, places in dates.items():
                total = math.fsum(values[place] for place in places)
                what = f"{name}, {day}, {measure}"
                found[f"{what}, mean"] = total / len(places)
                # Every draw is this date, and the players add nothing.
                change = len(dates) * (total - len(places) * mean) / len(values)
                found[f"{what}, two-way end"] = mean + change
    return found


def lines(found: Published) -> Iterator[tuple[str, dict[str, str]]]:
    for name, text in found.files.items():
        if name.endswith(".csv"):
            for line in csv.DictReader(io.StringIO(text)):
                yield name, line


def numbers(found: Published) -> Iterator[tuple[str, float]]:
    """Every cell that is a number, with where it is."""
    for name, line in lines(found):
        for column, cell in line.items():
            try:
                yield f"{name} {column} {[*line.values()][1:5]}", float(cell)
            except ValueError:
                continue


# The attack.


@pytest.mark.parametrize("candidate", [False, True], ids=["no candidate", "candidate"])
@pytest.mark.parametrize("name", CASES)
def test_no_public_number_is_that_of_a_single_date(
    name: str, candidate: bool, publisher: Publisher
) -> None:
    case = CASES[name]
    data = built(case, candidate=candidate)
    hidden = secrets(data, case.played)
    assert len(hidden) >= 16
    given = {
        f"{where}: {what}"
        for where, number in numbers(publisher(data))
        for what, secret in hidden.items()
        if math.isclose(number, secret, rel_tol=1e-9, abs_tol=1e-12)
    }
    assert sorted(given)[:5] == []


def test_no_table_has_a_date_interval_when_all_matches_are_on_three_dates(
    publisher: Publisher,
) -> None:
    """Every date has enough matches here, so that every table and nearly every group is shown."""
    kinds = {"kind": TOURNAMENT, "club": club(1)}
    played = [
        one for day in (12, 20, 32) for chosen in ({}, kinds) for one in some(day, 40, **chosen)
    ]
    data = built(Case(played), candidate=True)
    shown, dated = defaultdict(int), []
    for name, line in lines(publisher(data)):
        if "by_date_low" not in line:
            continue
        shown[line.get("table") or name] += bool(line.get("value") or line.get("observed"))
        if line["by_date_low"] or line["by_date_high"]:
            dated.append((name, [*line.values()][:6]))
    assert dated[:5] == []
    tables = ("rows.csv", "differences.csv", "reliability.csv", "point-share.csv", "segments.csv")
    parts = ("experience", "live_frozen", "match_type", "month", "break", "exact_share")
    assert all(shown[one] for one in (*tables, *parts, "no_burn_in")), shown


def test_the_lopsided_teams_have_no_interval_on_three_dates(publisher: Publisher) -> None:
    teams = [Teams(0.4, 0.0, day=(12, 20, 27)[n % 3], points=(11, n % 9)) for n in range(90)]
    data = lopsided_cycle(teams)
    with pytest.MonkeyPatch.context() as patch:
        rate_teams(patch, [(data, teams)])
        found = publisher(data)
    bins = [
        line
        for name, line in lines(found)
        if name == "lopsided-teams.csv" and line["kind"] == "bin" and line["value"]
    ]
    assert len(bins) == 2
    assert [(line["by_date_low"], line["by_date_high"]) for line in bins] == [("", "")] * 2
    assert not any(line["two_way_low"] or line["two_way_high"] for line in bins)
