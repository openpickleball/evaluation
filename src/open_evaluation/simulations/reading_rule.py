# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reading rule of the study of win_weight and bridges, from the verdicts alone.

It was fixed before any result was seen. It is applied to each win_weight and to each bridge
weight by itself, never to a mix, and it says something about simulated leagues only.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from .pool_leagues import LinkWorld, Meeting, ThrowWorld
from .study import Verdict
from .win_weight_study import (
    BRIDGE_CONTROLS,
    BRIER_OWN,
    BY_WAY,
    GAP,
    HONEST_MEASURES,
    K_CONTROLS,
    LINKED_MEASURES,
    LOOSE_MEASURES,
    PRESENT,
    THROW_MEASURES,
    WIN_WEIGHTS,
    ContrastRow,
    Measure,
    Part,
    World,
    measures_of,
)

ENOUGH = 4  # worlds


class Answer(StrEnum):
    TOWARD = "points toward a trial"
    AWAY = "points away"
    UNDECIDED = "undecided"


@dataclass(frozen=True)
class Count:
    """In how many of the worlds something holds for a measure."""

    name: str
    worlds: int
    of: int


@dataclass(frozen=True)
class Outcome:
    setting: str
    routes: tuple[Count, ...]  # the worlds that count for each way toward a trial
    held: tuple[Count, ...]  # what points toward a trial, when all its conditions hold
    against: tuple[Count, ...]  # what points away
    blocked: tuple[Count, ...]  # the measures that are worse somewhere and so close a route
    worse: tuple[Count, ...]  # every measure that is worse somewhere
    same_by_k: tuple[Count, ...]  # routes that only fail because a K control does the same
    not_settled: int
    verdicts: int  # that the rule reads

    @property
    def both(self) -> bool:
        return bool(self.held and self.against)

    @property
    def answer(self) -> Answer:
        if self.held and not self.against:
            return Answer.TOWARD
        if self.against and not self.held:
            return Answer.AWAY
        return Answer.UNDECIDED


class _Verdicts:
    """The verdicts of one part, by world, setting, reference and measure."""

    def __init__(self, rows: Iterable[ContrastRow], part: Part) -> None:
        self.worlds = part.worlds
        self._found = {
            (row.world, row.setting, row.against, row.measure): row.verdict
            for row in rows
            if row.part == part.name
        }

    def of(self, world: World, setting: str, measure: Measure, against: str = PRESENT) -> Verdict:
        return self._found[world.name, setting, against, measure.name]

    def count(
        self,
        wanted: Verdict,
        worlds: Sequence[World],
        setting: str,
        measure: Measure,
        against: str = PRESENT,
    ) -> Count:
        """The worlds with this verdict, of those in which the measure has one."""
        own = [world for world in worlds if measure in measures_of(world)]
        hits = sum(self.of(world, setting, measure, against) is wanted for world in own)
        return Count(measure.name, hits, len(own))


def read_outcomes(rows: Sequence[ContrastRow], parts: Iterable[Part]) -> list[Outcome]:
    """The outcome of every setting that the rule is for, in the order of the parts."""
    found = []
    for part in parts:
        verdicts = _Verdicts(rows, part)
        for setting in part.settings:
            if setting.name in WIN_WEIGHTS:
                found.append(_win_weight(verdicts, setting.name))
            elif setting.name in BRIDGE_CONTROLS:
                found.append(_bridge(verdicts, setting.name))
    return found


def _some(counts: Iterable[Count]) -> tuple[Count, ...]:
    return tuple(count for count in counts if count.worlds)


def _win_weight(verdicts: _Verdicts, setting: str) -> Outcome:
    worlds = [world for world in verdicts.worlds if isinstance(world, ThrowWorld)]

    def counted(measure: Measure) -> Count:
        """The worlds that count: better there, and neither K control is."""
        hits = 0
        for world in worlds:
            by_k = [verdicts.of(world, control.name, measure) for control in K_CONTROLS]
            better = verdicts.of(world, setting, measure) is Verdict.BETTER
            hits += better and Verdict.BETTER not in by_k
        return Count(measure.name, hits, len(worlds))

    honest, thrown = (
        [verdicts.count(Verdict.WORSE, worlds, setting, measure) for measure in measures]
        for measures in (HONEST_MEASURES, THROW_MEASURES)
    )
    accuracy_open = not _some(honest)
    tanking_open = accuracy_open and not _some(thrown)
    tanking = [m for own in BY_WAY.values() for m in (own.drop_own, own.after_own)]
    routes = []
    held = []
    closed = []
    for measure in (BRIER_OWN, *tanking):
        is_open = accuracy_open if measure is BRIER_OWN else tanking_open
        own = counted(measure)
        routes.append(own)
        better = verdicts.count(Verdict.BETTER, worlds, setting, measure)
        if is_open and own.worlds >= ENOUGH:
            held.append(own)
        elif is_open and better.worlds >= ENOUGH:
            closed.append(better)
    # The tanking route holds with one of its measures, so then K closes none of the others.
    tanking_held = any(count.name != BRIER_OWN.name for count in held)
    read = [verdicts.of(w, setting, measure) for w in worlds for measure in measures_of(w)]
    return Outcome(
        setting,
        tuple(routes),
        tuple(held),
        against=tuple(c for c in _some([*honest, *thrown]) if 2 * c.worlds >= c.of),
        blocked=_some([*honest, *thrown]),
        worse=_some([*honest, *thrown]),
        same_by_k=tuple(c for c in closed if c.name == BRIER_OWN.name or not tanking_held),
        not_settled=read.count(Verdict.NOT_SETTLED),
        verdicts=len(read),
    )


def _bridge(verdicts: _Verdicts, setting: str) -> Outcome:
    own = [world for world in verdicts.worlds if isinstance(world, LinkWorld)]
    linked = [world for world in own if world.meeting is Meeting.LINKED]
    loose = [world for world in own if world.meeting is Meeting.NEVER]
    control = BRIDGE_CONTROLS[setting]

    better = verdicts.count(Verdict.BETTER, linked, setting, GAP)
    beyond = verdicts.count(Verdict.BETTER, linked, setting, GAP, control)
    beyond = Count(f"{beyond.name}, against the control", beyond.worlds, beyond.of)
    worse = [verdicts.count(Verdict.WORSE, linked, setting, m) for m in LINKED_MEASURES]
    blocked = [count for count in worse if count.name != GAP.name]
    for measure in LOOSE_MEASURES:
        count = verdicts.count(Verdict.WORSE, loose, setting, measure)
        blocked.append(Count(f"{count.name} (loose pool)", count.worlds, count.of))

    routes = (better, beyond)
    holds = min(better.worlds, beyond.worlds) >= ENOUGH and not _some(blocked)
    against = [count for count in worse if count.worlds >= ENOUGH]
    # A verdict that is not settled is no evidence against a setting.
    equal = verdicts.count(Verdict.NO_MATERIAL_DIFFERENCE, linked, setting, GAP).worlds
    no_gain = equal + sum(count.worlds for count in worse if count.name == GAP.name)
    if not better.worlds and no_gain >= ENOUGH:
        name = f"{GAP.name}, {Verdict.WORSE} or {Verdict.NO_MATERIAL_DIFFERENCE}"
        against.insert(0, Count(name, no_gain, better.of))
    read = [
        verdicts.of(world, setting, measure)
        for world in (*linked, *loose)
        for measure in measures_of(world)
    ]
    read += [verdicts.of(world, setting, GAP, control) for world in linked]
    return Outcome(
        setting,
        routes,
        routes if holds else (),
        against=tuple(against),
        blocked=_some(blocked),
        worse=_some([*(count for count in worse if count.name == GAP.name), *blocked]),
        same_by_k=(),
        not_settled=read.count(Verdict.NOT_SETTLED),
        verdicts=len(read),
    )
