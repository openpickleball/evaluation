# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of reliability against rating error on simulated leagues (issue #18, part 1).

The seed, the sizes, the worlds, the labels, the measures and the bars were fixed before any
result was seen, in docs/plans/2026-12-26-issue-18-reliability-study.md.

A reading is one player after one night. The first leagues of a world are its tuning leagues.
They fit a mapping from each label to the error that it stands for, and pick the strength of
each candidate. Every other number comes from the test leagues after them. A league only gives
one number to a comparison, because the readings of a player are not independent.
"""

import math
import statistics
from bisect import bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, fields
from itertools import batched, pairwise

from ..intervals import Interval
from .label_leagues import Event, LabelLeague, LabelWorld, play_labelled, players_of
from .labels import CANDIDATES, LABELS, MATCHES, PRESENT, RD_ALONE, LabelEngine, label_values
from .league import night_date
from .rating import V1
from .study import ALPHA, StudySizes, Verdict, lowest, paired_interval, verdict
from .suite import in_processes

NAME = "reliability"
SEED = 20261227
SIZES = StudySizes(tuning=100, test=400, nights=26)
BASE = V1

FALL_BAR = 0.02
STATED_BAR = 0.05
GAIN_BAR = 0.002
LEAST_LEAGUES = 50  # of a comparison
KNOTS = 101  # the whole labels from 0 to 100
BIN_STARTS = (0, 20, 40, 60, 80, 90, 100)

CLOSE = 0.25  # errors for information
FAR = 0.4
STRONG_LEAN = 2.0
REACHED = (60, 90)
ESTABLISHED = "established"
TARGETS = (*(str(level) for level in REACHED), ESTABLISHED)
CHECKPOINTS = {Event.TANKING: (18, 26), Event.FABRICATED: (5, 10, 26)}

STEADY = "steady"  # the first world, and the mapping that is fitted on it
POOLED = "pooled"
MAPPINGS = (STEADY, POOLED)
REGULARS = "regulars"
SPECIAL = "special players"
OVERALL = "all scenarios"
EVERYONE = "all players"

SCENARIOS = (
    LabelWorld(STEADY),
    LabelWorld("drift", step_sd=0.05),
    LabelWorld("shock", Event.SHOCK),
    LabelWorld("improvers", Event.IMPROVERS),
    LabelWorld("newcomers", Event.NEWCOMERS),
    LabelWorld("closed group", Event.CLOSED_GROUP, group_mean=3.0),
    LabelWorld("fixed pairs", Event.FIXED_PAIRS),
    LabelWorld("tanking", Event.TANKING),
    LabelWorld("fabricated", Event.FABRICATED),
    LabelWorld("breaks", Event.BREAKS),
    LabelWorld("self-reporters", Event.SELF_REPORTERS, self_reported_form_sd=1.2),
)
OTHER_ASSUMPTIONS = (
    LabelWorld("less noise", form_sd=0.3),
    LabelWorld("more noise", form_sd=1.2),
    LabelWorld("fast drift", step_sd=0.10),
    LabelWorld("wider skill", skill_sd=0.8),
    LabelWorld("closed group, same level", Event.CLOSED_GROUP, group_mean=3.8),
)
WORLDS = (*SCENARIOS, *OTHER_ASSUMPTIONS)

_NAMES = tuple(label.name for label in LABELS)
_CANDIDATE_LABELS = tuple(label.name for label in LABELS if label.candidate is not None)
# Each label that is compared, with the label that it is compared with.
_CONTRASTS = (
    *((name, PRESENT) for name in _NAMES if name != PRESENT),
    *((name, reference) for reference in (RD_ALONE, MATCHES) for name in _CANDIDATE_LABELS),
)


def cells(worlds: Iterable[LabelWorld]) -> list[tuple[str, str]]:
    """Every world with each kind of player that it has."""
    return [
        (world.name, kind)
        for world in worlds
        for kind in (REGULARS, SPECIAL)
        if kind == REGULARS or players_of(world)[1]
    ]


def comparisons_in(worlds: Sequence[LabelWorld]) -> int:
    """The comparisons of the three measures. All scenarios together are one more cell of gains."""
    bins = len(BIN_STARTS)
    apart = len(cells(worlds)) * (bins - 1 + len(MAPPINGS) * bins)
    return apart + (len(cells(worlds)) + 1) * len(_CONTRASTS)


# Verdicts

NOT_SETTLED = str(Verdict.NOT_SETTLED)
TOO_FEW = "too few leagues"


@dataclass(frozen=True)
class Words:
    """What the verdicts of one measure are called, and the difference that matters in it."""

    bar: float
    above: str
    below: str
    within: str

    @property
    def every(self) -> tuple[str, ...]:
        return (self.above, self.below, self.within, NOT_SETTLED, TOO_FEW)


FALL = Words(FALL_BAR, "falls", "rises", str(Verdict.NO_MATERIAL_DIFFERENCE))
STATED = Words(STATED_BAR, "stated error too small", "stated error too large", "holds")
GAIN = Words(GAIN_BAR, str(Verdict.BETTER), str(Verdict.WORSE), str(Verdict.NO_MATERIAL_DIFFERENCE))


@dataclass(frozen=True)
class Finding:
    """A mean difference over leagues. Too few of them have no interval."""

    leagues: int
    interval: Interval | None
    corrected: Interval | None


def finding(differences: Sequence[float], compared: int) -> Finding:
    count = len(differences)
    if count < LEAST_LEAGUES:
        return Finding(count, None, None)
    return Finding(
        count,
        paired_interval(differences, ALPHA / 2),
        paired_interval(differences, ALPHA / compared / 2),
    )


def judge(found: Finding, words: Words) -> str:
    if found.corrected is None:
        return TOO_FEW
    names = {
        Verdict.BETTER: words.above,
        Verdict.WORSE: words.below,
        Verdict.NO_MATERIAL_DIFFERENCE: words.within,
        Verdict.NOT_SETTLED: NOT_SETTLED,
    }
    return names[verdict(found.corrected, words.bar)]


# Readings


@dataclass(frozen=True)
class Reading:
    """One player after one night."""

    night: int  # from 1
    player: str
    kind: str
    error: float  # above 0 when rated too high, against the mean of the regulars
    raw_error: float  # the rating minus true skill
    labels: tuple[float, ...]  # in the order of LABELS
    matches: int  # that counted
    verified: int
    held: bool  # the engine shows less than the present label
    lean: float | None

    @property
    def size(self) -> float:
        """The error that the mappings and the losses use."""
        return abs(self.error)


def readings(league: LabelLeague) -> Iterator[Reading]:
    """The readings that count. Those of a special player start with the event."""
    live = LabelEngine(BASE.cfg)
    kinds = dict.fromkeys(league.regulars, REGULARS) | dict.fromkeys(league.special, SPECIAL)
    for night, (matches, skill) in enumerate(zip(league.nights, league.skill, strict=True), 1):
        for match in matches:
            live.record(match)
        day = night_date(night - 1)
        reference = statistics.fmean(
            live.truth_rating(player) - skill[player] for player in league.regulars
        )
        for player, kind in kinds.items():
            facts = live.facts(player, day)
            if facts is None or (kind == SPECIAL and night < league.starts):
                continue
            raw_error = live.truth_rating(player) - skill[player]
            yield Reading(
                night=night,
                player=player,
                kind=kind,
                error=raw_error - reference,
                raw_error=raw_error,
                labels=label_values(facts),
                matches=facts.matches,
                verified=live.state(player).verified_matches_played,
                held=live.reliability(player, day) < facts.present,
                lean=facts.lean,
            )


def read_league(world: LabelWorld, seed: int, number: int, nights: int) -> list[Reading]:
    return list(readings(play_labelled(world, seed, number, nights)))


# Sums and mappings

# For each whole label with a reading: the readings, their errors and their squared errors.
type Sums = Mapping[int, tuple[float, float, float]]
type ErrorMapping = tuple[float, ...]  # the expected error at each whole label


def add_up(own: Iterable[Reading], label: int) -> Sums:
    found: dict[int, tuple[float, float, float]] = {}
    for reading in own:
        knot = math.floor(reading.labels[label])
        count, errors, squares = found.get(knot, (0, 0.0, 0.0))
        found[knot] = (count + 1, errors + reading.size, squares + reading.size**2)
    return found


def _count(sums: Sums) -> float:
    return sum(count for count, _, _ in sums.values())


def mean_loss(sums: Sums, mapping: Sequence[float]) -> float:
    """The mean squared distance of the errors of a league from those that a mapping gives."""
    total = math.fsum(
        squares - 2 * mapping[knot] * errors + count * mapping[knot] ** 2
        for knot, (count, errors, squares) in sums.items()
    )
    return total / _count(sums)


@dataclass
class Pool:
    """The sums of many leagues, of which each weighs the same."""

    leagues: int = 0
    sums: list[list[float]] = field(default_factory=lambda: [[0.0] * 3 for _ in range(KNOTS)])

    def add(self, sums: Sums) -> None:
        count = _count(sums)
        if not count:
            return
        self.leagues += 1
        for knot, own in sums.items():
            self.sums[knot] = [a + b / count for a, b in zip(self.sums[knot], own, strict=True)]

    @classmethod
    def of(cls, pools: Iterable["Pool"]) -> "Pool":
        found = cls()
        for pool in pools:
            found.leagues += pool.leagues
            found.sums = [
                [a + b for a, b in zip(mine, own, strict=True)]
                for mine, own in zip(found.sums, pool.sums, strict=True)
            ]
        return found

    def loss(self, mapping: Sequence[float]) -> float:
        """The mean over the leagues of the loss of each."""
        total = math.fsum(
            squares - 2 * stated * errors + weight * stated**2
            for stated, (weight, errors, squares) in zip(mapping, self.sums, strict=True)
        )
        return total / self.leagues


def fit(pool: Pool) -> ErrorMapping:
    """The mean error at each whole label, made non-increasing.

    A label without a reading has the value of the next lower one with a reading, and below
    the lowest of those its value holds.
    """
    blocks: list[list[float]] = []  # the first knot, the weight and the errors
    for knot, (weight, errors, _) in enumerate(pool.sums):
        if not weight:
            continue
        blocks.append([knot, weight, errors])
        while len(blocks) > 1 and _mean_error(blocks[-1]) > _mean_error(blocks[-2]):
            _, weight, errors = blocks.pop()
            blocks[-1][1] += weight
            blocks[-1][2] += errors
    if not blocks:
        raise ValueError("a mapping needs a reading")
    starts = [first for first, _, _ in blocks]
    return tuple(
        _mean_error(blocks[max(0, bisect_right(starts, knot) - 1)]) for knot in range(KNOTS)
    )


def _mean_error(block: Sequence[float]) -> float:
    _, weight, errors = block
    return errors / weight


@dataclass(frozen=True)
class Mappings:
    own: Mapping[str, ErrorMapping]  # of the present label, by world
    pooled: tuple[ErrorMapping, ...]  # of each label, from all scenarios

    def of_present(self) -> dict[str, ErrorMapping]:
        """The two mappings that the second measure checks."""
        return {STEADY: self.own[STEADY], POOLED: self.pooled[_NAMES.index(PRESENT)]}


def pick(losses: Sequence[float]) -> dict[str, str]:
    """For each candidate its strength with the lowest loss, and the first one in a tie."""
    found = {}
    for candidate in CANDIDATES:
        own = [at for at, label in enumerate(LABELS) if label.candidate == candidate]
        found[candidate] = LABELS[own[lowest([losses[at] for at in own])]].name
    return found


# What is kept of a league


@dataclass(frozen=True)
class BinLook:
    readings: int
    close: float  # the share within CLOSE
    raw_error: float


@dataclass(frozen=True)
class KindLook:
    """One kind of player in one league. A share or a mean of nothing is None."""

    readings: int
    sums: tuple[Sums, ...]  # by label
    bins: tuple[BinLook | None, ...]  # of the present label
    held: float
    held_error: float | None
    free_error: float | None
    free_error_from_60: float | None
    established: tuple[float, ...]  # by label
    far_established: tuple[float | None, ...]  # of the readings with a large error
    leans: int
    leans_to_error: float | None


def _mean(values: Iterable[float | None]) -> float | None:
    """The mean of the values that there are."""
    known = [value for value in values if value is not None]
    return statistics.fmean(known) if known else None


def _is_established(reading: Reading, label: int) -> bool:
    cfg = BASE.cfg
    return (
        reading.labels[label] >= cfg.established_reliability_threshold
        and reading.verified >= cfg.established_min_verified_matches
    )


def bin_of(label: float) -> int:
    return bisect_right(BIN_STARTS, label) - 1


def _bin_look(own: Sequence[Reading]) -> BinLook | None:
    if not own:
        return None
    return BinLook(
        len(own),
        statistics.fmean(reading.size <= CLOSE for reading in own),
        statistics.fmean(abs(reading.raw_error) for reading in own),
    )


def kind_look(own: Sequence[Reading]) -> KindLook:
    by_bin: list[list[Reading]] = [[] for _ in BIN_STARTS]
    for reading in own:
        by_bin[bin_of(reading.labels[0])].append(reading)
    free = [reading for reading in own if not reading.held]
    far = [reading for reading in own if reading.size >= FAR]
    leaning = [r for r in own if r.lean is not None and abs(r.lean) >= STRONG_LEAN]
    labels = range(len(LABELS))
    return KindLook(
        readings=len(own),
        sums=tuple(add_up(own, label) for label in labels),
        bins=tuple(_bin_look(here) for here in by_bin),
        held=statistics.fmean(reading.held for reading in own),
        held_error=_mean(reading.size for reading in own if reading.held),
        free_error=_mean(reading.size for reading in free),
        free_error_from_60=_mean(r.size for r in free if r.labels[0] >= REACHED[0]),
        established=tuple(
            statistics.fmean(_is_established(reading, label) for reading in own) for label in labels
        ),
        far_established=tuple(
            _mean(_is_established(reading, label) for reading in far) for label in labels
        ),
        leans=len(leaning),
        # Better than predicted points to a rating that is too low.
        leans_to_error=_mean(reading.lean * reading.error < 0 for reading in leaning),
    )


type Reached = tuple[tuple[float, ...], ...]  # by target and player, infinite for never


def first_reached(own: Sequence[Reading], players: Sequence[str]) -> tuple[Reached, ...]:
    """For each label, the counted matches of each player at the first night on a target."""
    by_player: dict[str, list[Reading]] = {player: [] for player in players}
    for reading in own:
        by_player[reading.player].append(reading)

    def first(player: str, holds: Callable[[Reading], bool]) -> float:
        return next((r.matches for r in by_player[player] if holds(r)), math.inf)

    found = []
    for label in range(len(LABELS)):
        targets: list[Callable[[Reading], bool]] = [
            lambda r, level=level, label=label: r.labels[label] >= level for level in REACHED
        ]
        targets.append(lambda r, label=label: _is_established(r, label))
        found.append(tuple(tuple(first(player, holds) for player in players) for holds in targets))
    return tuple(found)


def label_differences(
    own: Iterable[Reading], twin: Iterable[Reading], players: Sequence[str], night: int
) -> tuple[float, ...]:
    """The players' mean of every label after a night, minus that in the twin.

    Before the first counted match the RD is at its maximum, so every label is 0.
    """

    def means(found: Iterable[Reading]) -> list[float]:
        here = [r.labels for r in found if r.night == night and r.player in players]
        return [
            math.fsum(labels[at] for labels in here) / len(players) for at in range(len(LABELS))
        ]

    return tuple(a - b for a, b in zip(means(own), means(twin), strict=True))


def moved_labels(
    own: Sequence[Reading], world: LabelWorld, seed: int, number: int, nights: int
) -> dict[int, tuple[float, ...]]:
    """What the special players did to their labels, against the honest twin of the league."""
    if world.event not in CHECKPOINTS:
        return {}
    twin = list(readings(play_labelled(world, seed, number, nights, honest=True)))
    _, special = players_of(world)
    return {
        night: label_differences(own, twin, special, night)
        for night in CHECKPOINTS[world.event]
        if night <= nights
    }


@dataclass(frozen=True)
class LeagueLook:
    kinds: Mapping[str, KindLook]
    reached: tuple[Reached, ...]  # by label, of the regulars
    moved: Mapping[int, tuple[float, ...]]  # by night and label

    def whole(self, label: int) -> Sums:
        """The sums of a label over all players."""
        return _together([look.sums[label] for look in self.kinds.values()])


def _together(parts: Sequence[Sums]) -> Sums:
    found: dict[int, tuple[float, float, float]] = {}
    for sums in parts:
        for knot, (count, errors, squares) in sums.items():
            had = found.get(knot, (0, 0.0, 0.0))
            found[knot] = (had[0] + count, had[1] + errors, had[2] + squares)
    return found


def look(
    own: Sequence[Reading], regulars: Sequence[str], moved: Mapping[int, tuple[float, ...]]
) -> LeagueLook:
    kinds = {}
    for kind in (REGULARS, SPECIAL):
        here = [reading for reading in own if reading.kind == kind]
        if here:
            kinds[kind] = kind_look(here)
    of_regulars = [reading for reading in own if reading.kind == REGULARS]
    return LeagueLook(kinds, first_reached(of_regulars, regulars), moved)


# The three measures. Each function gives the differences of the leagues that have one.


def _bin_means(sums: Sums, value: Callable[[int], float]) -> list[float | None]:
    """The mean error of a league in each bin, minus a value at each whole label."""
    counts, totals = [0.0] * len(BIN_STARTS), [0.0] * len(BIN_STARTS)
    for knot, (count, errors, _) in sums.items():
        at = bin_of(knot)
        counts[at] += count
        totals[at] += errors - count * value(knot)
    return [total / count if count else None for total, count in zip(totals, counts, strict=True)]


def step_differences(leagues: Iterable[Sums]) -> list[list[float]]:
    """For each pair of neighbouring bins, the mean error of the lower minus the higher one."""
    found: list[list[float]] = [[] for _ in pairwise(BIN_STARTS)]
    for sums in leagues:
        means = _bin_means(sums, lambda knot: 0.0)
        for step, (lower, higher) in zip(found, pairwise(means), strict=True):
            if lower is not None and higher is not None:
                step.append(lower - higher)
    return found


def stated_differences(leagues: Iterable[Sums], mapping: Sequence[float]) -> list[list[float]]:
    """For each bin, the observed error minus the one that the mapping states."""
    found: list[list[float]] = [[] for _ in BIN_STARTS]
    for sums in leagues:
        for own, mean in zip(found, _bin_means(sums, mapping.__getitem__), strict=True):
            if mean is not None:
                own.append(mean)
    return found


def over_scenarios(losses: Sequence[Sequence[float]]) -> list[float]:
    """For each league number, the mean over the scenarios."""
    return [statistics.fmean(own) for own in zip(*losses, strict=True)]


# The results


@dataclass(frozen=True)
class StepRow:
    """The error in a bin minus that in the next higher one."""

    world: str
    kind: str
    bin: int  # the lower one
    finding: Finding
    verdict: str


@dataclass(frozen=True)
class StatedRow:
    """The observed error minus the stated one."""

    world: str
    kind: str
    mapping: str
    bin: int
    finding: Finding
    verdict: str


@dataclass(frozen=True)
class GainRow:
    """The loss of another label minus that of this one."""

    world: str
    kind: str
    label: str
    against: str
    finding: Finding
    verdict: str


@dataclass(frozen=True)
class LossRow:
    world: str
    kind: str
    label: str
    loss: float | None


@dataclass(frozen=True)
class BinRow:
    """For information: means over leagues of the mean of each."""

    world: str
    kind: str
    bin: int
    readings: int
    leagues: int
    error: float | None
    close: float | None
    raw_error: float | None


@dataclass(frozen=True)
class ShownRow:
    world: str
    kind: str
    readings: int
    held: float | None
    held_error: float | None
    free_error: float | None
    free_error_from_60: float | None


@dataclass(frozen=True)
class ReachRow:
    world: str
    label: str
    target: str
    median: float | None  # None when it is not reached
    share: float  # of the players, who got there


@dataclass(frozen=True)
class EstablishedRow:
    world: str
    kind: str
    label: str
    established: float | None
    far_established: float | None


@dataclass(frozen=True)
class LeanRow:
    world: str
    kind: str
    leans: int
    to_error: float | None


@dataclass(frozen=True)
class MovedRow:
    world: str
    night: int
    label: str
    interval: Interval


@dataclass(frozen=True)
class Rows:
    """The rows of one world or of all."""

    steps: list[StepRow] = field(default_factory=list)
    stated: list[StatedRow] = field(default_factory=list)
    gains: list[GainRow] = field(default_factory=list)
    losses: list[LossRow] = field(default_factory=list)
    bins: list[BinRow] = field(default_factory=list)
    shown: list[ShownRow] = field(default_factory=list)
    reached: list[ReachRow] = field(default_factory=list)
    established: list[EstablishedRow] = field(default_factory=list)
    leans: list[LeanRow] = field(default_factory=list)
    moved: list[MovedRow] = field(default_factory=list)

    def extend(self, other: "Rows") -> None:
        for own in fields(Rows):
            getattr(self, own.name).extend(getattr(other, own.name))


@dataclass(frozen=True, kw_only=True)
class ReliabilityResults(Rows):
    """The rows of all worlds, and what the tuning leagues gave."""

    seed: int
    sizes: StudySizes
    scenarios: tuple[str, ...]
    others: tuple[str, ...]
    compared: int  # the comparisons that the correction is for
    mappings: Mappings
    tuning_losses: tuple[float, ...]  # by label
    picks: Mapping[str, str]  # the label of each candidate at its picked strength

    @property
    def cells(self) -> list[tuple[str, str]]:
        return [(row.world, row.kind) for row in self.shown]


def gain_rows(
    world: str, kind: str, losses: Mapping[str, Sequence[float]], compared: int
) -> list[GainRow]:
    """Every contrast of a cell, from the loss of each label in each league."""
    rows = []
    for name, reference in _CONTRASTS:
        differences = [a - b for a, b in zip(losses[reference], losses[name], strict=True)]
        found = finding(differences, compared)
        rows.append(GainRow(world, kind, name, reference, found, judge(found, GAIN)))
    return rows


def reach_row(world: str, label: str, target: str, counts: Sequence[float]) -> ReachRow:
    """A player who never got there counts as later than everybody who did."""
    middle = statistics.median(counts)
    share = statistics.fmean(math.isfinite(count) for count in counts)
    return ReachRow(world, label, target, middle if math.isfinite(middle) else None, share)


def _losses(leagues: Iterable[Sequence[Sums]], mappings: Mappings) -> dict[str, list[float]]:
    """The loss of every label in every league, each with its own pooled mapping."""
    return {
        name: [mean_loss(sums[at], mappings.pooled[at]) for sums in leagues]
        for at, name in enumerate(_NAMES)
    }


def rows_of_world(
    world: LabelWorld, leagues: Sequence[LeagueLook], mappings: Mappings, compared: int
) -> Rows:
    rows = Rows()
    name = world.name
    for _, kind in cells([world]):
        own = [league.kinds[kind] for league in leagues if kind in league.kinds]
        present = [found.sums[0] for found in own]
        for at, differences in enumerate(step_differences(present)):
            found = finding(differences, compared)
            rows.steps.append(StepRow(name, kind, at, found, judge(found, FALL)))
        for mapping, stated in mappings.of_present().items():
            for at, differences in enumerate(stated_differences(present, stated)):
                found = finding(differences, compared)
                rows.stated.append(StatedRow(name, kind, mapping, at, found, judge(found, STATED)))
        losses = _losses([found.sums for found in own], mappings)
        rows.gains.extend(gain_rows(name, kind, losses, compared))
        rows.losses.extend(
            LossRow(name, kind, label, _mean(each)) for label, each in losses.items()
        )
        _inform(rows, name, kind, own)
    for at, label in enumerate(_NAMES):
        if label != MATCHES:
            for which, target in enumerate(TARGETS):
                counts = [count for league in leagues for count in league.reached[at][which]]
                rows.reached.append(reach_row(name, label, target, counts))
    for night in leagues[0].moved:
        for at, label in enumerate(_NAMES):
            interval = paired_interval([x.moved[night][at] for x in leagues], ALPHA / 2)
            rows.moved.append(MovedRow(name, night, label, interval))
    return rows


def _inform(rows: Rows, world: str, kind: str, own: Sequence[KindLook]) -> None:
    """The numbers without a verdict of one cell."""
    errors = [_bin_means(found.sums[0], lambda knot: 0.0) for found in own]
    for at in range(len(BIN_STARTS)):
        here = [found.bins[at] for found in own if found.bins[at] is not None]
        rows.bins.append(
            BinRow(
                world,
                kind,
                at,
                readings=sum(found.readings for found in here),
                leagues=len(here),
                error=_mean(means[at] for means in errors),
                close=_mean(found.close for found in here),
                raw_error=_mean(found.raw_error for found in here),
            )
        )
    rows.shown.append(
        ShownRow(
            world,
            kind,
            readings=sum(found.readings for found in own),
            held=_mean(found.held for found in own),
            held_error=_mean(found.held_error for found in own),
            free_error=_mean(found.free_error for found in own),
            free_error_from_60=_mean(found.free_error_from_60 for found in own),
        )
    )
    for at, label in enumerate(_NAMES):
        if label != MATCHES:
            rows.established.append(
                EstablishedRow(
                    world,
                    kind,
                    label,
                    established=_mean(found.established[at] for found in own),
                    far_established=_mean(found.far_established[at] for found in own),
                )
            )
    rows.leans.append(
        LeanRow(
            world,
            kind,
            leans=sum(found.leans for found in own),
            to_error=_mean(found.leans_to_error for found in own),
        )
    )


# The run. A process plays one league, rates it, and returns only sums.


@dataclass(frozen=True)
class _Task:
    world: LabelWorld
    seed: int
    number: int
    nights: int

    def read(self) -> list[Reading]:
        return read_league(self.world, self.seed, self.number, self.nights)


def _tune(task: _Task) -> tuple[Sums, ...]:
    """The sums of every label over all players."""
    own = task.read()
    return tuple(add_up(own, label) for label in range(len(LABELS)))


def _test(task: _Task) -> LeagueLook:
    own = task.read()
    regulars, _ = players_of(task.world)
    return look(own, regulars, moved_labels(own, task.world, task.seed, task.number, task.nights))


def _tasks(worlds: Iterable[LabelWorld], seed: int, numbers: range, nights: int) -> list[_Task]:
    return [_Task(world, seed, number, nights) for world in worlds for number in numbers]


def _pools(leagues: Iterable[Sequence[Sums]]) -> list[Pool]:
    """The tuning leagues of one world, by label."""
    pools = [Pool() for _ in LABELS]
    for league in leagues:
        for pool, sums in zip(pools, league, strict=True):
            pool.add(sums)
    return pools


def run_reliability(seed: int, sizes: StudySizes, jobs: int) -> ReliabilityResults:
    """Both phases of every world. The number of jobs changes no result."""
    scenarios = [world.name for world in SCENARIOS]
    worlds = (*SCENARIOS, *OTHER_ASSUMPTIONS)
    compared = comparisons_in(worlds)
    tuning = range(sizes.tuning)
    testing = range(sizes.tuning, sizes.tuning + sizes.test)

    tuned = in_processes(_tune, _tasks(worlds, seed, tuning, sizes.nights), jobs)
    pools = {
        world.name: _pools(leagues)
        for world, leagues in zip(worlds, batched(tuned, sizes.tuning), strict=True)
    }
    pooled = [Pool.of(own) for own in zip(*(pools[name] for name in scenarios), strict=True)]
    mappings = Mappings(
        own={name: fit(own[_NAMES.index(PRESENT)]) for name, own in pools.items()},
        pooled=tuple(fit(pool) for pool in pooled),
    )
    tuning_losses = tuple(
        pool.loss(mapping) for pool, mapping in zip(pooled, mappings.pooled, strict=True)
    )

    rows = Rows()
    whole: list[dict[str, list[float]]] = []  # the losses of each scenario over all players
    tested = in_processes(_test, _tasks(worlds, seed, testing, sizes.nights), jobs)
    # Each world is summed up as soon as it is done, so that few leagues are in memory.
    for world, leagues in zip(worlds, batched(tested, sizes.test), strict=True):
        rows.extend(rows_of_world(world, leagues, mappings, compared))
        if world.name in scenarios:
            sums = [[league.whole(at) for at in range(len(LABELS))] for league in leagues]
            whole.append(_losses(sums, mappings))
    overall = {name: over_scenarios([losses[name] for losses in whole]) for name in _NAMES}
    rows.gains.extend(gain_rows(OVERALL, EVERYONE, overall, compared))
    rows.losses.extend(
        LossRow(OVERALL, EVERYONE, name, _mean(each)) for name, each in overall.items()
    )
    return ReliabilityResults(
        **{own.name: getattr(rows, own.name) for own in fields(Rows)},
        seed=seed,
        sizes=sizes,
        scenarios=tuple(scenarios),
        others=tuple(world.name for world in OTHER_ASSUMPTIONS),
        compared=compared,
        mappings=mappings,
        tuning_losses=tuning_losses,
        picks=pick(tuning_losses),
    )
