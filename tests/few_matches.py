# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented cycles with few matches, their reports, and the arithmetic of METHOD.md on its own.

The reports come from the function that a real score uses, on a run that a real score began. The
arithmetic uses nothing of the package, so that a test does not repeat a mistake of it.
"""

import math
import random
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

import pytest
from open_engine import Match, MatchType

from conftest import engine_match, match_id
from open_evaluation import score
from open_evaluation.candidate_sections import BUILDERS, Section
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import CyclePlan, ParametersCandidate, Rule
from open_evaluation.cycle_report import render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.engine_run import Prediction
from score_data import NO_CANDIDATE, RELEASE, cycle_of
from score_repo import FEW, ScorePlace

SEED = 20261114
KINDS = (MatchType.LEAGUE, MatchType.TOURNAMENT)
type Row = tuple[date, str, tuple[str, ...], float]


# The cycles.


def plan(rule: Rule) -> CyclePlan:
    if rule == "none":
        return NO_CANDIDATE
    candidate = ParametersCandidate(
        "parameters", RELEASE.parameter_set, {"k_min": 0.02}, "3" * 16, RELEASE
    )
    reason = "It is | faster." if rule == "feature" else None
    return CyclePlan(1, rule, candidate, None, False, None, reason)


def window_match(number: int, rng: random.Random, kinds: Sequence[MatchType]) -> Match:
    """The match of this number in the window, of one of four groups of four players."""
    first = 4 * (number % 4)
    return engine_match(
        100 + number,
        day=11 + number % 30,
        a=(first + 1, first + 2),
        b=(first + 3, first + 4),
        games=rng.choice((((11, 5),), ((5, 11),), ((11, 9),))),
        match_type=kinds[number % len(kinds)],
    )


def predictions(
    matches: Iterable[Match], rng: random.Random, gone: Collection[int] = ()
) -> dict[str, Prediction]:
    """Invented predictions, without those of the matches of these numbers in the window."""
    left_out = {match_id(100 + number) for number in gone}
    found = {}
    for match in matches:
        share, chance = round(rng.uniform(0.3, 0.7), 4), round(rng.uniform(0.1, 0.9), 4)
        if match.match_id not in left_out:
            found[match.match_id] = Prediction(match.match_id, share, chance)
    return found


def few_cycle(
    scored: int,
    *,
    default: Collection[int] = (),
    candidate: Collection[int] | None = None,
    rule: Rule = "parameter-set",
    kinds: Sequence[MatchType] = KINDS,
    seed: int = 1,
) -> CycleData:
    """A cycle with this many scored matches, of which each side declined these numbers.

    None means that there is no candidate.
    """
    rng = random.Random(seed)
    ledger = [
        engine_match(10 * group + n, day=n, a=(first + 1, first + 2), b=(first + 3, first + 4))
        for group, first in enumerate(range(0, 16, 4))
        for n in range(5)
    ]
    ledger += [window_match(number, rng, kinds) for number in range(scored)]
    data = cycle_of(ledger)
    data = replace(
        data,
        scored=data.eligible_window,
        locked=predictions(ledger, rng),
        default=predictions(data.window, rng, default),
        candidate=None if candidate is None else predictions(data.window, rng, candidate),
        plan=plan("none" if candidate is None else rule),
    )
    assert len(data.scored) == scored
    return data


def predicted_by(data: CycleData, side: Mapping[str, Prediction]) -> list[Match]:
    return [match for match in data.scored if match.match_id in side]


# The reports.


@dataclass(frozen=True)
class Published:
    result: CycleResult
    files: dict[str, str]
    sets: Collection[frozenset[str]]

    @property
    def text(self) -> str:
        return self.files["report.md"]


class _Began(BaseException):
    """The run is there, and nothing is computed yet."""


class Publisher:
    """What a score computes and writes for a cycle with any data, locked or as a deviation."""

    def __init__(self, place: ScorePlace) -> None:
        self.locked = self._began(place)
        place.score()
        self.deviation = self._began(place, deviation="To see it again.")

    @staticmethod
    def _began(place: ScorePlace, **options: object) -> Any:
        """The run of a score, taken just before it computes."""
        found = []

        def stop(run: object, *args: object, **given: object) -> None:
            found.append(run)
            raise _Began

        with pytest.MonkeyPatch.context() as patch, pytest.raises(_Began):
            patch.setattr(score, "_compute", stop)
            place.score(**options)
        return found[0]

    def __call__(
        self, data: CycleData, *, deviation: bool = False, ship: object = None
    ) -> Published:
        run = self.deviation if deviation else self.locked
        run = replace(run, base=replace(run.base, plan=data.plan), resamples=FEW)
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(score, "build_cycle_data", lambda *args, **given: data)
            result, sets = score._compute(
                run, "nothing-found", deviation=1 if deviation else None, ship=ship
            )
        return Published(result, render(result), sets)


def make_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand-ins for the parts that only a candidate's report has. The caps hold."""
    for name in ("rating_shifts", "segments", "change_caps"):
        caps = "within" if name == "change_caps" else None
        section = Section(f"Invented {name}", "A line.", {f"{name}.csv": "a\n1\n"}, {}, caps)
        monkeypatch.setitem(BUILDERS, name, lambda data, section=section: section)


def part(text: str, title: str) -> str:
    """The report from this heading to the next one of its level."""
    return text.split(f"\n## {title}\n")[1].split("\n## ")[0]


# The arithmetic of METHOD.md, sections 5 and 7.


def team_a_won(match: Match) -> bool:
    return sum(a > b for a, b in match.games) > len(match.games) / 2


def brier(match: Match, chance: float) -> float:
    return (chance - team_a_won(match)) ** 2


def log_loss(match: Match, chance: float) -> float:
    return -math.log(chance if team_a_won(match) else 1 - chance)


def row_of(match: Match, value: float) -> Row:
    return (match.played_on, match.match_id, (*match.team_a, *match.team_b), value)


def mean(rows: Iterable[Row]) -> float:
    values = [value for *_, value in rows]
    return math.fsum(values) / len(values)


def two_way(rows: Iterable[Row], resamples: int = FEW) -> tuple[float, float, float] | None:
    """The mean and its 95% interval, dates and players resampled apart, by weights that add up."""
    ordered = sorted(rows, key=lambda row: row[:2])
    days = list(dict.fromkeys(day for day, *_ in ordered))
    if len(days) < 2:
        return None
    people = list(dict.fromkeys(one for row in ordered for one in sorted(row[2])))
    middle, rng, means = mean(ordered), random.Random(SEED), []
    for _ in range(resamples):
        by_day = Counter(days[rng.randrange(len(days))] for _ in days)
        by_player = Counter(people[rng.randrange(len(people))] for _ in people)
        changes = [
            (by_day[day] - 1 + sum(by_player[one] - 1 for one in four)) * (value - middle)
            for day, _, four, value in ordered
        ]
        means.append(middle + math.fsum(changes) / len(ordered))
    means.sort()
    return middle, _percentile(means, 0.025), _percentile(means, 0.975)


def _percentile(ordered: Sequence[float], share: float) -> float:
    place = share * (len(ordered) - 1)
    low = math.floor(place)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (place - low)
