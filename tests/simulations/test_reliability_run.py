# SPDX-License-Identifier: AGPL-3.0-or-later
"""A whole run on made-up readings, against a second and simpler calculation.

The made-up leagues have special players, other assumptions, spread and a different value for
every label. The checks work on the readings themselves, and share only the t interval with the
code of the study.
"""

import math
import random
import statistics
from collections.abc import Callable, Iterable, Sequence
from functools import cache

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations import reliability_study as study
from open_evaluation.simulations.label_leagues import Event, LabelWorld
from open_evaluation.simulations.labels import CANDIDATES, LABELS
from open_evaluation.simulations.reliability_study import (
    REGULARS,
    SPECIAL,
    Finding,
    Reading,
    ReliabilityResults,
    run_reliability,
)
from open_evaluation.simulations.study import StudySizes, paired_interval

SEED = 5
SIZES = StudySizes(tuning=3, test=52, nights=26)
SCENARIOS = (
    LabelWorld("steady"),
    LabelWorld("drift", step_sd=0.05),
    LabelWorld("shock", Event.SHOCK),
    LabelWorld("tanking", Event.TANKING),
)
OTHERS = (LabelWorld("less noise", form_sd=0.3), LabelWorld("apart", Event.CLOSED_GROUP))
WORLDS = [world.name for world in (*SCENARIOS, *OTHERS)]
CELLS = [
    (name, kind)
    for name in WORLDS
    for kind in (REGULARS, SPECIAL)
    if kind == REGULARS or name in ("shock", "tanking", "apart")
]
COMPARED = 9 * (6 + 14 + 21 + 38) + 21 + 38
NAMES = [label.name for label in LABELS]
TUNING, TEST = range(3), range(3, 55)
VALUES = (5.0, 25.5, 45.0, 59.0, 60.0, 85.0, 95.5, 100.0)
EDGES = ((0, 20), (20, 40), (40, 60), (60, 80), (80, 90), (90, 100), (100, 101))


@cache
def league(world: str, seed: int, number: int) -> list[Reading]:
    """Readings whose errors follow each label more or less closely, in each world its own way."""
    rng = random.Random(f"{world}-{seed}-{number}")
    level = 0.2 + 0.15 * WORLDS.index(world) + (0.1 if number in TUNING else 0.0)
    rows = []
    for kind, count in ((REGULARS, 9), (SPECIAL, 2 if (world, SPECIAL) in CELLS else 0)):
        first = {"apart": "Q"}.get(world, "P") if kind == SPECIAL else "P"
        offset = 1 if kind == SPECIAL else 20
        for player in range(count):
            for night in (1, 2, 3):
                truth = rng.randrange(len(VALUES))
                labels = tuple(
                    VALUES[truth if rng.random() < 0.4 else rng.randrange(8)] for _ in LABELS
                )
                size = level + 0.05 * (7 - truth) + rng.uniform(0, 0.2) + 0.3 * (kind == SPECIAL)
                rows.append(
                    Reading(
                        night=night,
                        player=f"{first}{player + offset:02d}",
                        kind=kind,
                        error=size * rng.choice((1, -1)),
                        raw_error=size * rng.choice((1.5, -0.5)),
                        labels=labels,
                        matches=3 * night + rng.randrange(3),
                        verified=rng.randrange(6),
                        held=rng.random() < 0.3,
                        lean=rng.choice((None, -2.5, 1.0, 3.0)),
                    )
                )
    return rows


@pytest.fixture(scope="module")
def results() -> ReliabilityResults:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study, "SCENARIOS", SCENARIOS)
        patch.setattr(study, "OTHER_ASSUMPTIONS", OTHERS)
        patch.setattr(study, "read_league", lambda world, *args: league(world.name, *args[:2]))

        def moved(own, world, seed, number, nights):
            assert own == league(world.name, seed, number)
            return {18: tuple(seed + number * at for at in range(22))} if world.event else {}

        patch.setattr(study, "moved_labels", moved)
        return run_reliability(SEED, SIZES, 1)


# The second calculation


def leagues_of(world: str) -> list[list[Reading]]:
    return [league(world, SEED, number) for number in TEST]


@cache
def mapping(worlds: tuple[str, ...], label: int) -> tuple[float, ...]:
    """The non-increasing fit, from its min-max formula."""
    points: dict[int, tuple[float, float]] = {}
    for world in worlds:
        for number in TUNING:
            own = league(world, SEED, number)
            for reading in own:
                knot = math.floor(reading.labels[label])
                weight, total = points.get(knot, (0.0, 0.0))
                points[knot] = (weight + 1 / len(own), total + abs(reading.error) / len(own))
    knots = sorted(points)

    def mean(first: int, last: int) -> float:
        here = [points[knot] for knot in knots[first : last + 1]]
        return sum(total for _, total in here) / sum(weight for weight, _ in here)

    fitted = [
        min(max(mean(i, j) for j in range(at, len(knots))) for i in range(at + 1))
        for at in range(len(knots))
    ]
    return tuple(fitted[max(0, sum(knot <= value for knot in knots) - 1)] for value in range(101))


POOLED = tuple(world.name for world in SCENARIOS)


def loss(own: Sequence[Reading], label: int) -> float:
    stated = mapping(POOLED, label)
    return statistics.fmean(
        (abs(reading.error) - stated[math.floor(reading.labels[label])]) ** 2 for reading in own
    )


def of_kind(own: Iterable[Reading], kind: str) -> list[Reading]:
    return [reading for reading in own if reading.kind == kind]


def in_bin(own: Iterable[Reading], at: int) -> list[Reading]:
    low, high = EDGES[at]
    return [reading for reading in own if low <= reading.labels[0] < high]


def mean_of(values: Iterable[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return pytest.approx(statistics.fmean(known)) if known else None


def by_league(cell: tuple[str, str], value: Callable[[list[Reading]], list[float]]) -> float | None:
    """The mean over the test leagues of the mean of each."""
    found = [value(of_kind(own, cell[1])) for own in leagues_of(cell[0])]
    return mean_of(statistics.fmean(own) if own else None for own in found)


def same(found: Finding, differences: Sequence[float]) -> bool:
    assert found.leagues == len(differences)
    if len(differences) < 50:
        return found.interval is None and found.corrected is None

    def close(own: Interval, expected: Interval) -> bool:
        return (own.estimate, own.low, own.high) == pytest.approx(
            (expected.estimate, expected.low, expected.high), abs=1e-9
        )

    return close(found.interval, paired_interval(differences, 0.025)) and close(
        found.corrected, paired_interval(differences, 0.025 / COMPARED)
    )


# The checks


def test_the_made_up_leagues_have_cells_with_and_without_enough_leagues(
    results: ReliabilityResults,
) -> None:
    assert COMPARED == 770 == results.compared
    assert results.cells == CELLS
    counts = [row.finding.leagues for row in results.steps]
    assert min(counts) < 50 <= max(counts)


def test_every_mapping_is_fitted_on_its_own_tuning_leagues(results: ReliabilityResults) -> None:
    assert list(results.mappings.own) == WORLDS
    for world in WORLDS:
        assert results.mappings.own[world] == pytest.approx(mapping((world,), 0))
    for label in range(22):
        assert results.mappings.pooled[label] == pytest.approx(mapping(POOLED, label))


def test_the_strengths_have_the_lowest_loss_on_the_tuning_leagues_of_the_scenarios(
    results: ReliabilityResults,
) -> None:
    def picked(worlds: Iterable[str], numbers: range) -> dict[str, str]:
        losses = [
            statistics.fmean(
                loss(league(world, SEED, number), label) for world in worlds for number in numbers
            )
            for label in range(22)
        ]
        if (worlds, numbers) == (POOLED, TUNING):
            assert results.tuning_losses == pytest.approx(losses)
        return {
            candidate: min(
                (label for label in LABELS if label.candidate == candidate),
                key=lambda label: losses[LABELS.index(label)],
            ).name
            for candidate in CANDIDATES
        }

    assert results.picks == picked(POOLED, TUNING)
    # Any other choice of leagues would pick otherwise here.
    for worlds, numbers in ((POOLED, TEST), (("steady",), TUNING), (tuple(WORLDS), TUNING)):
        assert picked(worlds, numbers) != results.picks


def test_every_step_and_every_stated_error(results: ReliabilityResults) -> None:
    def means(cell: tuple[str, str], at: int, stated: Sequence[float]) -> list[float | None]:
        found = []
        for own in leagues_of(cell[0]):
            here = in_bin(of_kind(own, cell[1]), at)
            values = [abs(r.error) - stated[math.floor(r.labels[0])] for r in here]
            found.append(statistics.fmean(values) if values else None)
        return found

    nothing = [0.0] * 101
    assert len(results.steps) == 9 * 6
    for row in results.steps:
        pairs = zip(
            means((row.world, row.kind), row.bin, nothing),
            means((row.world, row.kind), row.bin + 1, nothing),
            strict=True,
        )
        assert same(row.finding, [a - b for a, b in pairs if a is not None and b is not None])
    mappings = {"steady": mapping(("steady",), 0), "pooled": mapping(POOLED, 0)}
    assert len(results.stated) == 9 * 14
    for row in results.stated:
        found = means((row.world, row.kind), row.bin, mappings[row.mapping])
        assert same(row.finding, [value for value in found if value is not None])


def test_every_difference_in_loss(results: ReliabilityResults) -> None:
    losses = {
        (*cell, name): [loss(of_kind(own, cell[1]), at) for own in leagues_of(cell[0])]
        for cell in CELLS
        for at, name in enumerate(NAMES)
    }
    for at, name in enumerate(NAMES):
        whole = [[loss(own, at) for own in leagues_of(world)] for world in POOLED]
        losses["all scenarios", "all players", name] = [
            statistics.fmean(own) for own in zip(*whole, strict=True)
        ]
    assert len(results.gains) == 10 * 59
    for row in results.gains:
        cell = (row.world, row.kind)
        pairs = zip(losses[(*cell, row.against)], losses[(*cell, row.label)], strict=True)
        assert same(row.finding, [a - b for a, b in pairs]), row
    assert {(r.world, r.kind, r.label): r.loss for r in results.losses} == {
        key: pytest.approx(statistics.fmean(values)) for key, values in losses.items()
    }


def test_the_information_of_every_cell(results: ReliabilityResults) -> None:
    for row in results.bins:
        cell = (row.world, row.kind)
        here = [in_bin(of_kind(own, row.kind), row.bin) for own in leagues_of(row.world)]
        assert (row.readings, row.leagues) == (sum(map(len, here)), sum(map(bool, here)))
        assert row.error == by_league(cell, lambda own, at=row.bin: sizes(in_bin(own, at)))
        assert row.close == by_league(
            cell, lambda own, at=row.bin: [size <= 0.25 for size in sizes(in_bin(own, at))]
        )
        assert row.raw_error == by_league(
            cell, lambda own, at=row.bin: [abs(r.raw_error) for r in in_bin(own, at)]
        )
    for row in results.shown:
        cell = (row.world, row.kind)
        assert row.held == by_league(cell, lambda own: [r.held for r in own])
        assert row.held_error == by_league(cell, lambda own: sizes(r for r in own if r.held))
        assert row.free_error == by_league(cell, lambda own: sizes(r for r in own if not r.held))
        assert row.free_error_from_60 == by_league(
            cell, lambda own: sizes(r for r in own if not r.held and r.labels[0] >= 60)
        )
    for row in results.leans:
        cell = (row.world, row.kind)
        leaning = [
            [r for r in of_kind(own, row.kind) if r.lean in (-2.5, 3.0)]
            for own in leagues_of(row.world)
        ]
        assert row.leans == sum(map(len, leaning))
        assert row.to_error == mean_of(
            statistics.fmean((r.lean > 0) != (r.error > 0) for r in own) if own else None
            for own in leaning
        )


def sizes(own: Iterable[Reading]) -> list[float]:
    return [abs(reading.error) for reading in own]


def test_what_is_established_and_the_matches_that_it_needs(results: ReliabilityResults) -> None:
    def established(reading: Reading, label: int) -> bool:
        return reading.labels[label] >= 60 and reading.verified >= 3

    assert len(results.established) == 9 * 21
    for row in results.established:
        at, cell = NAMES.index(row.label), (row.world, row.kind)
        assert row.established == by_league(
            cell, lambda own, at=at: [established(r, at) for r in own]
        )
        assert row.far_established == by_league(
            cell, lambda own, at=at: [established(r, at) for r in own if abs(r.error) >= 0.4]
        )
    assert len(results.reached) == 6 * 21 * 3
    for row in results.reached:
        at = NAMES.index(row.label)
        counts = []
        for own in leagues_of(row.world):
            for player in regular_names(row.world):
                counts.append(
                    next(
                        (
                            r.matches
                            for r in own
                            if r.player == player
                            and (
                                established(r, at)
                                if row.target == "established"
                                else r.labels[at] >= int(row.target)
                            )
                        ),
                        math.inf,
                    )
                )
        middle = statistics.median(counts)
        assert row.median == (None if middle == math.inf else middle)
        assert row.share == pytest.approx(statistics.fmean(x < math.inf for x in counts))


def regular_names(world: str) -> list[str]:
    first = {"shock": 5, "tanking": 3}.get(world, 1)
    return [f"P{number:02d}" for number in range(first, 29)]


def test_the_moved_labels_are_those_of_the_test_leagues(results: ReliabilityResults) -> None:
    assert len(results.moved) == 3 * 22
    for row in results.moved:
        at = NAMES.index(row.label)
        expected = paired_interval([SEED + number * at for number in TEST], 0.025)
        assert row.night == 18
        assert (row.interval.estimate, row.interval.low, row.interval.high) == pytest.approx(
            (expected.estimate, expected.low, expected.high)
        )
