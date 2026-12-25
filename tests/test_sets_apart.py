# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sums of the published sets give away a few matches through the table with no burn-in."""

import random
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace

import pytest
from open_engine import Match, MatchType

from conftest import engine_match, match_id
from open_evaluation import information
from open_evaluation.cycle_data import CycleData
from open_evaluation.information import Information, build_information
from open_evaluation.rows import Table
from open_evaluation.stability import weekly_ratings
from score_data import NO_CANDIDATE
from set_algebra import few_apart
from test_declined_groups import crowd
from test_hidden_groups import of_table, shown_groups
from test_information import FEW, cycle_with, flat, table_of

ENGINES = ("locked", "candidate", "default", "Elo")
GROUPS = {"0": 300, "1 to 4": 600, "5 or more": 100}  # the first match number of each
SIZE = 60
TOURNAMENT = 25


def window() -> list[Match]:
    """Sixty matches of each experience group, over two months and two match types."""
    history = [engine_match(number, day=number) for number in range(5)]
    history += crowd(2000, 500, SIZE, day=5)
    played = crowd(1000, 300, SIZE, day=12) + crowd(2000, 600, SIZE, day=12)
    played += [engine_match(100 + n, day=11 + n % 29) for n in range(SIZE)]
    kinds = [MatchType.TOURNAMENT] * TOURNAMENT + [MatchType.LEAGUE] * (SIZE - TOURNAMENT)
    return [*history, *(replace(m, match_type=kinds[n % SIZE]) for n, m in enumerate(played))]


LEDGER = window()
BASE = cycle_with(LEDGER, plan=replace(NO_CANDIDATE, rule="parameter-set"))
type Declines = Mapping[tuple[str, str], Sequence[int]]


def cycle(declines: Declines) -> tuple[CycleData, Table]:
    """The numbers in a group that each engine or tuned Elo declined."""
    kept = {
        engine: {match.match_id for match in LEDGER}
        - {
            match_id(GROUPS[group] + number)
            for (who, group), numbers in declines.items()
            if who == engine
            for number in numbers
        }
        for engine in ENGINES
    }
    sides = {
        engine: {key: one for key, one in flat(LEDGER, 0.6, 0.8).items() if key in kept[engine]}
        for engine in ENGINES[:3]
    }
    scored = tuple(m for m in BASE.eligible_window if m.match_id in kept["locked"])
    data = replace(BASE, scored=scored, **sides)
    table = table_of(data)
    elo = table.tuned["Elo"]
    elo = replace(
        elo, calibrated={key: one for key, one in elo.calibrated.items() if key in kept["Elo"]}
    )
    common = tuple(m for m in data.scored if m.match_id in kept["default"] & kept["Elo"])
    return data, replace(table, common=common, tuned={**table.tuned, "Elo": elo})


@pytest.fixture(autouse=True)
def no_replays(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the replays give has no part in this, and they take nearly all the time."""
    ratings = weekly_ratings(LEDGER, BASE.cfg)
    monkeypatch.setattr(information, "weekly_ratings", lambda *_: ratings)
    monkeypatch.setattr(information, "trajectories", lambda *_: {})
    chances = {match.match_id: 0.6 for match in LEDGER}
    monkeypatch.setattr(information, "frozen_chances", lambda *_: chances)


def informed(declines: Declines) -> Information:
    return build_information(*cycle(declines), FEW)


def gets_counts_only(predicted: Collection[str], total: Sequence[frozenset[str]]) -> bool:
    """Whether a system gets counts only (METHOD.md, section 7), beside the sets that all have."""
    own = total[0] & predicted
    return len(own) < 20 or few_apart([own], total) is not None


def published(declines: Declines, found: Information) -> dict[str, frozenset[str]]:
    """The sets with results of the locked release or the candidate, by METHOD.md's definitions."""
    data, table = cycle(declines)
    locked, candidate, default = (set(one) for one in (data.locked, data.candidate, data.default))
    elo = set(table.tuned["Elo"].calibrated)
    groups = {
        group: {match_id(first + number) for number in range(SIZE)}
        for group, first in GROUPS.items()
    }
    scored = groups["5 or more"] & locked
    by_id = {match.match_id: match for match in LEDGER}
    shown = {
        f"{one.table} {one.group}" if one.table != "no_burn_in" else "no_burn_in"
        for one in found.measures
        if one.estimate.value is not None
    }
    kinds = {
        f"match_type {kind.value}": {m for m in scored if by_id[m].match_type is kind}
        for kind in MatchType
    }
    total = [frozenset(scored), *(frozenset(kinds[name]) for name in kinds.keys() & shown)]
    by_candidate, by_default = (gets_counts_only(one, total) for one in (candidate, default))
    if not by_candidate and not by_default:
        both = [frozenset(scored & one) for one in (candidate, default)]
        by_default = few_apart(both, total) is not None
    if by_default:  # then the defaults take no match out of the others
        default = set().union(*groups.values())
    sets = {
        "scored": scored,
        "common": scored & default & elo,
        "candidate comparison": scored & candidate,
        "no_burn_in": set().union(*groups.values()) & locked & candidate,
        **{f"experience {name}": one & locked & default & elo for name, one in groups.items()},
        **{
            f"month {one}": {m for m in scored if f"{by_id[m].played_on:%Y-%m}" == one}
            for one in ("2027-03", "2027-04")
        },
        **kinds,
    }
    always = {"scored", "common"} | (set() if by_candidate else {"candidate comparison"})
    return {name: frozenset(one) for name, one in sets.items() if one and name in always | shown}


def patterns(seed: int, count: int) -> list[Declines]:
    """Declines of each side, in runs of numbers that overlap in many ways."""
    rng = random.Random(seed)
    found = []
    for _ in range(count):
        declines = {}
        for engine in ENGINES:
            for group in GROUPS:
                size = rng.choice((*[0] * 24, 1, 5, 19, 20, 20, 25, 40, SIZE))
                start = rng.choice((0, 0, 0, 5, 20, SIZE - size))
                if size:
                    declines[engine, group] = [n for n in range(start, start + size) if n < SIZE]
        found.append(declines)
    return found


def test_no_combination_of_the_published_sets_gives_away_a_few_matches() -> None:
    shown, leaks = 0, []
    for declines in patterns(seed=9, count=300):
        found = informed(declines)
        sets = published(declines, found)
        total = sets.pop("no_burn_in", None)
        if total is None:
            continue
        shown += 1
        # What the sets of the other tables tell without this one is not its doing.
        apart = few_apart([total], [*sets.values()])
        if apart is not None:
            leaks.append((apart, declines))
    assert shown >= 30
    assert not leaks, f"{len(leaks)} of {shown}, the first of {leaks[0][0]} matches: {leaks[0][1]}"


@pytest.mark.parametrize("engine", ["default", "Elo"])
@pytest.mark.parametrize("group", ["0", "1 to 4"])
@pytest.mark.parametrize("count", [1, 19])
def test_a_few_matches_without_a_baseline_hide_the_metrics(
    count: int, group: str, engine: str
) -> None:
    # They are in the total and in no experience group.
    found = informed({(engine, group): range(count)})
    measures = of_table(found, "no_burn_in")
    assert {one.estimate.matches for one in measures} == {3 * SIZE}
    assert shown_groups(measures) == set()
    assert all(one.withheld for one in measures)


def test_enough_matches_without_a_baseline_hide_nothing() -> None:
    declines = {("default", "0"): range(20), ("Elo", "1 to 4"): range(20)}
    assert shown_groups(of_table(informed(declines), "no_burn_in")) == {"all"}


def test_the_few_matches_between_two_groups_of_enough_hide_the_metrics() -> None:
    # Each side declined twenty, and nineteen of them are the same ones.
    declines = {("candidate", "0"): range(20), ("default", "0"): range(1, 21)}
    assert shown_groups(of_table(informed(declines), "no_burn_in")) == set()
