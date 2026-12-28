# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ends of a two-way interval do not give the result of a small date (METHOD.md, section 7).

The seed and the line-ups are known, so a reader can draw the resamples again. On 2 or 3 dates few
sums are unknown. The reader takes each result that the few matches of the small date can have,
adds every split of the other wins that gives the public mean, and works out both ends. When only
some of the results lead to ends that a report has, the report gives the result away.

The arithmetic here is that of the attacker, and has no part of the package in it.
"""

import csv
import io
import json
import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from functools import cache
from itertools import product

import pytest
from open_engine import Match, MatchType

import few_matches
import segment_data
from conftest import DAY, player
from few_matches import SEED, Published, Publisher
from open_evaluation import intervals, segments
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from open_evaluation.score_record import scored_criteria
from score_repo import ScorePlace, copy_scoring
from segment_data import Played, cycle, many_submitters, match_of, rate_as_chosen

RESAMPLES = 400
SETS = ("scored set", "month", "match type", "rating band")
FIRST, SECOND, SUBSTITUTE = (1, 2, 3, 4), (5, 6, 7, 8), (1, 2, 3, 5)
# The foursome of each date, the small one last. In the last one a single match has the substitute.
LINE_UPS = {
    "a foursome per date": [FIRST, SECOND, (9, 10, 11, 12)],
    "a substitute on the small date": [FIRST, FIRST, SUBSTITUTE],
    "a substitute in one match": [FIRST, FIRST, FIRST],
}
SIDES = ("locked", "candidate", "default")
# Of every match, so that a public mean gives how many were won in all and not which ones.
CHANCES = {"chance": 0.7, "candidate": 0.6, "default": 0.55}


# The cycles.


@dataclass(frozen=True)
class Case:
    """The matches of a window, of which one published set is on 2 or 3 dates."""

    data: CycleData
    played: Sequence[Played]
    days: tuple[int, ...]  # those of the set, with the small one last


def small_case(where: str, line_up: str, dates: int, *, candidate: bool, result: int) -> Case:
    """The small date has one match, or two when one of them has the substitute."""
    one_match = line_up == "a substitute in one match"
    sizes = (*((30, 20) if dates == 3 else (20,)), 2 if one_match else 1)
    # April begins on day 31.
    days = (32, 34, 36)[:dates] if where == "month" else (13, 17, 21)[:dates]
    foursomes = LINE_UPS[line_up]
    foursomes = [*foursomes[: dates - 1], foursomes[-1]]
    own = {"kind": MatchType.TOURNAMENT} if where == "match type" else {}
    own |= {"rating": 4.2} if where == "rating band" else {}
    own |= CHANCES
    played = [
        Played(day=day, won=n % 5 > 1, **own)
        for day, size in zip(days[:-1], sizes[:-1], strict=True)
        for n in range(size)
    ]
    for place in range(sizes[-1]):
        played.append(Played(day=days[-1], won=bool(result >> place & 1), **own))
    small = len(played)
    if where != "scored set":
        played += [Played(day=11 + n % 19, won=n % 5 > 1, **CHANCES) for n in range(95)]
    original = segment_data._match

    def with_line_up(number: int, one: Played) -> Match:
        match = original(number, one)
        if number >= small:
            return match
        four = foursomes[days.index(one.day)]
        if one_match and number == small - 1:
            four = SUBSTITUTE
        a, b, c, d = map(player, four)
        return replace(match, team_a=(a, b), team_b=(c, d))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(segment_data, "_match", with_line_up)
        data = many_submitters(cycle(played, "parameter-set" if candidate else "none"))
    if candidate:
        ratings = {form: {} for form in ("doubles", "singles")}
        data = replace(
            data,
            locked_version="1.1.0",
            candidate_settings=without_labels(data.cfg.to_dict()),
            locked_ratings=ratings,
            candidate_ratings=ratings,
        )
    return Case(data, played, days)


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        made = Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("two-way")))
        patch.setattr(few_matches, "FEW", RESAMPLES)
        patch.setattr(segments, "RESAMPLES", RESAMPLES)
        yield made


def published(publisher: Publisher, case: Case) -> Published:
    with pytest.MonkeyPatch.context() as patch:
        rate_as_chosen(patch, [(case.data, case.played)])
        return publisher(case.data)


# What a reader can work out.


def set_of(where: str, case: Case) -> list[Match]:
    """The matches of the set, in the order of the draws."""

    def inside(match: Match) -> bool:
        own = match_of(case.played, match.match_id)
        match where:
            case "month":
                return match.played_on.month == 4
            case "match type":
                return own.kind is MatchType.TOURNAMENT
            case "rating band":
                return own.rating == 4.2
            case _:
                return True

    found = [match for match in case.data.scored if inside(match)]
    return sorted(found, key=lambda match: (match.played_on, match.match_id))


def values_of(case: Case, match: Match) -> dict[str, tuple[float, float]]:
    """What the match adds to each mean when team A lost, and when it won."""
    chance = {
        side: getattr(case.data, side)[match.match_id].win_probability
        for side in SIDES
        if getattr(case.data, side)
    }
    found: dict[str, tuple[float, float]] = {}
    for side, p in chance.items():
        found[f"{side} brier"] = (p**2, (p - 1) ** 2)
        found[f"{side} log_loss"] = (-math.log(1 - p), -math.log(p))
        found[f"{side} accuracy"] = (0.0, 1.0)
    for one, other in (("locked", "candidate"), ("default", "locked")):
        if one in chance and other in chance:
            for measure in ("brier", "log_loss"):
                first, second = found[f"{one} {measure}"], found[f"{other} {measure}"]
                found[f"{one} less {other} {measure}"] = (
                    first[0] - second[0],
                    first[1] - second[1],
                )
    return found


type Unit = tuple[int, tuple[str, ...]]  # the place of the date, and the players


@cache
def weights(units: tuple[Unit, ...], people: tuple[str, ...]) -> list[list[int]]:
    """How much more or less often than once each resample has the matches of a unit."""
    rng, found = random.Random(SEED), []
    days = max(day for day, _ in units) + 1
    for _ in range(RESAMPLES):
        by_day = Counter(rng.randrange(days) for _ in range(days))
        drawn = Counter(people[rng.randrange(len(people))] for _ in people)
        found.append([by_day[day] - 1 + sum(drawn[one] - 1 for one in four) for day, four in units])
    return found


def ends_of(
    units: tuple[Unit, ...], people: tuple[str, ...], sums: Sequence[float], mean: float, many: int
) -> tuple[float, float]:
    """The ends of the interval, when the units add these sums of (value - mean)."""
    means = sorted(
        mean + math.fsum(w * s for w, s in zip(row, sums, strict=True)) / many
        for row in weights(units, people)
    )
    return few_matches._percentile(means, 0.025), few_matches._percentile(means, 0.975)


def ends_by_result(
    where: str, case: Case
) -> dict[str, dict[tuple[int, ...], set[tuple[float, float]]]]:
    """By measure and by result of the small date: the ends that fit the public mean."""
    matches = set_of(where, case)
    dates = [[m for m in matches if (m.played_on - DAY).days == day] for day in case.days]
    *large, small = dates
    people = tuple(dict.fromkeys(one for m in matches for one in sorted((*m.team_a, *m.team_b))))
    units = (
        *((place, (*own[0].team_a, *own[0].team_b)) for place, own in enumerate(large)),
        *((len(large), (*one.team_a, *one.team_b)) for one in small),
    )
    won = {m.match_id: int(m.games[0][0] > m.games[0][1]) for m in matches}
    found: dict[str, dict[tuple[int, ...], set[tuple[float, float]]]] = {}
    of_match = {m.match_id: values_of(case, m) for m in matches}
    for measure in of_match[matches[0].match_id]:
        value = {name: own[measure] for name, own in of_match.items()}
        total = math.fsum(value[name][y] for name, y in won.items())
        mean = total / len(matches)
        by_result = found[measure] = defaultdict(set)
        for result in product((0, 1), repeat=len(small)):
            last = [value[m.match_id][y] for m, y in zip(small, result, strict=True)]
            for wins in product(*(range(len(own) + 1) for own in large)):
                sums = [
                    many * value[own[0].match_id][1] + (len(own) - many) * value[own[0].match_id][0]
                    for own, many in zip(large, wins, strict=True)
                ]
                if not math.isclose(math.fsum((*sums, *last)), total, abs_tol=1e-9):
                    continue
                away = [s - len(own) * mean for s, own in zip(sums, large, strict=True)]
                away += [one - mean for one in last]
                by_result[result].add(ends_of(units, people, away, mean, len(matches)))
    return found


type Pair = tuple[float, float, int]  # both ends, and to how many decimals they are given


def pairs(found: Published) -> Iterator[tuple[str, Pair]]:
    """Every interval of the CSV files, the report and score.json."""
    for name, text in found.files.items():
        if name.endswith(".csv"):
            for line in csv.DictReader(io.StringIO(text)):
                for kind in ("two_way", "by_date"):
                    if line.get(f"{kind}_low"):
                        low, high = (float(line[f"{kind}_{end}"]) for end in ("low", "high"))
                        yield f"{name} {[*line.values()][1:6]}", (low, high, 12)
    number = r"([+-]?\d+\.\d{4})"
    for low, high in re.findall(rf"\[{number}, {number}\]", found.text):
        yield "report.md", (float(low), float(high), 4)
    comparison, decision = found.result.comparison, found.result.decision
    if comparison is not None and decision is not None:
        deciding = [comparison.differences[one].two_way for one in ("brier", "log_loss")]
        for one in json.loads(
            json.dumps([asdict(one) for one in scored_criteria(decision.criteria, *deciding)])
        ):
            for bound in one.values():
                if isinstance(bound, Mapping):
                    yield "score.json", (bound["low"], bound["high"], 12)


def told(where: str, case: Case, found: Published) -> list[str]:
    """Where a published interval fits some results of the small date and not the others."""
    public = defaultdict(set)
    for place, pair in pairs(found):
        public[pair].add(place)
    given = []
    for measure, by_result in ends_by_result(where, case).items():
        for pair, places in public.items():
            fits = {
                result
                for result, every in by_result.items()
                if any(same(pair, ends) for ends in every)
            }
            if 0 < len(fits) < len(by_result):
                given += [f"{place}, {measure}: {sorted(fits)}" for place in sorted(places)]
    return given


def same(pair: Pair, ends: tuple[float, float]) -> bool:
    *public, digits = pair
    near = 0.5 * 10**-digits + 1e-9
    return all(abs(a - b) <= near for a, b in zip(public, ends, strict=True))


# The attack.


CASES = [
    (where, line_up, dates, candidate)
    for where, line_up, dates, candidate in product(SETS, LINE_UPS, (2, 3), (False, True))
    # Only a candidate's report has rating bands.
    if candidate or where != "rating band"
]


@pytest.mark.parametrize(("where", "line_up", "dates", "candidate"), CASES)
def test_no_two_way_interval_gives_the_result_of_a_small_date(
    where: str, line_up: str, dates: int, candidate: bool, publisher: Publisher
) -> None:
    for result in (0, 1):
        case = small_case(where, line_up, dates, candidate=candidate, result=result)
        assert told(where, case, published(publisher, case))[:3] == []


@pytest.mark.parametrize("dates", [2, 3])
@pytest.mark.parametrize("line_up", LINE_UPS)
def test_without_the_rule_the_attack_finds_the_real_result(
    line_up: str, dates: int, publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(intervals, "SINGLE_DATES", 1)
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 1)
    for result in (0, 1):
        case = small_case("scored set", line_up, dates, candidate=True, result=result)
        given = told("scored set", case, published(publisher, case))
        few = 2 if line_up == "a substitute in one match" else 1
        real = tuple(result >> place & 1 for place in range(few))
        files = {one.split()[0].rstrip(",") for one in given if str(real) in one}
        names = {"rows.csv", "differences.csv", "information.csv", "report.md", "score.json"}
        assert files >= names
