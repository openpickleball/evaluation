# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the match-count study. Its bars were fixed before the run, with the design."""

import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence

from .match_count_study import (
    EDGES,
    FIT_SIZES,
    GATE_GROUPS,
    GATE_SIZES,
    GRID,
    LEAST_GAIN,
    NO_CHANGE,
    RETUNE_WORLDS,
    SEED,
    TEST_SIZES,
    VARIETY_CLUBS,
    VARIETY_WORLDS,
    Row,
    label,
)

REPORT_NAME = "match-counts.md"
CSV_NAMES = ("cells.csv",)
FALSE_PASS_BAR = 0.05
POWER_BAR = 0.80
CLEAR_GAIN = 0.0015  # the least true gain whose power decides the size of a test
HARMFUL_FIT_BAR = 0.05
SMALL_BIAS = 0.015
SPREAD_BAR = 0.0005  # half of the least gain
_Z = statistics.NormalDist().inv_cdf(0.975)

type Key = tuple[str, str, str, str, int]
type Cells = dict[Key, list[Row]]


def cells(rows: Iterable[Row]) -> Cells:
    found: Cells = defaultdict(list)
    for row in rows:
        what = "fit" if row.what.startswith("fit ") else row.what
        found[row.part, row.world, row.group, what, row.size].append(row)
    return dict(found)


def rate(rows: Sequence[Row]) -> float:
    return sum(bool(row.passed) for row in rows) / len(rows)


def wilson(share: float, count: int) -> tuple[float, float]:
    middle = share + _Z**2 / (2 * count)
    half = _Z * math.sqrt(share * (1 - share) / count + _Z**2 / (4 * count**2))
    return (middle - half) / (1 + _Z**2 / count), (middle + half) / (1 + _Z**2 / count)


def smallest(sizes: Iterable[int], holds: Callable[[int], bool]) -> str:
    """The least size at which the bar holds, there and at every larger one."""
    kept = None
    for size in sorted(sizes, reverse=True):
        if not holds(size):
            break
        kept = size
    return "none of these sizes" if kept is None else f"{kept:,}"


def _mean(rows: Sequence[Row]) -> float:
    return statistics.fmean(row.estimate for row in rows)


def _table(head: Sequence[str], body: Iterable[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    return [*lines, *("| " + " | ".join(line) + " |" for line in body), ""]


def markdown(rows: Sequence[Row]) -> str:
    found = cells(rows)
    group = "side-out doubles"
    worlds = [world.name for world in RETUNE_WORLDS]
    most = max(TEST_SIZES)

    def truth(world: str, name: str) -> float:
        return _mean(found["retune", world, group, f"mean {name}", most])

    def tested(world: str, name: str, size: int) -> list[Row]:
        return found["retune", world, group, f"test {name}", size]

    pairs = [(world, label(change)) for world in worlds for change in EDGES]
    useless = [pair for pair in pairs if truth(*pair) <= 0]
    clear = [pair for pair in pairs if truth(*pair) >= CLEAR_GAIN]
    slight = [pair for pair in pairs if LEAST_GAIN <= truth(*pair) < CLEAR_GAIN]
    leagues = len(tested(*pairs[0], most))

    def false_alarm(size: int) -> bool:
        rates = (rate(tested(*pair, size)) for pair in useless)
        return any(wilson(share, leagues)[0] > FALSE_PASS_BAR for share in rates)

    def powered(size: int) -> bool:
        return bool(clear) and all(rate(tested(*pair, size)) >= POWER_BAR for pair in clear)

    def span(which: Sequence[tuple[str, str]], size: int) -> str:
        rates = [rate(tested(*pair, size)) for pair in which]
        return f"{min(rates):.1%} to {max(rates):.1%}" if rates else "no such change"

    lines = [
        "# How many matches a retune needs, on simulated leagues",
        "",
        f"Every league is made up. Seed {SEED}, {leagues} leagues in each cell. The design and the "
        "bars were public before the run. Simulated leagues are not real play.",
        "",
        "## The test of a retune",
        "",
        f"The least size that finds every true gain of {CLEAR_GAIN} or more in at least "
        f"{POWER_BAR:.0%} of leagues: **{smallest(TEST_SIZES, powered)}** matches.",
        "",
        f"False passes: the bar {'fails' if any(map(false_alarm, TEST_SIZES)) else 'holds'} "
        f"(no change without a true gain may pass clearly more often than {FALSE_PASS_BAR:.0%}).",
        "",
        *_table(
            (
                "New matches",
                f"No true gain ({len(useless)} cells)",
                f"True gain {LEAST_GAIN} to {CLEAR_GAIN} ({len(slight)})",
                f"True gain {CLEAR_GAIN} or more ({len(clear)})",
            ),
            [
                (f"{size:,}", span(useless, size), span(slight, size), span(clear, size))
                for size in TEST_SIZES
            ],
        ),
        "## The fit of a retune",
        "",
    ]
    true_gain = {
        (world, label(change)): 0.0 if change == NO_CHANGE else truth(world, label(change))
        for world in worlds
        for change in GRID
    }

    def picks(world: str, size: int) -> list[float]:
        chosen = found["retune", world, group, "fit", size]
        return [true_gain[world, row.what.removeprefix("fit ")] for row in chosen]

    def harmful(world: str, size: int) -> float:
        gains = picks(world, size)
        return sum(gain < 0 for gain in gains) / len(gains)

    fit_size = smallest(
        FIT_SIZES, lambda size: all(harmful(world, size) <= HARMFUL_FIT_BAR for world in worlds)
    )
    lines += [
        f"The least size whose fit picks a harmful change in at most {HARMFUL_FIT_BAR:.0%} of "
        f"leagues in every world: **{fit_size}** matches.",
        "",
        *_table(
            (
                "World",
                "Matches fitted",
                "Harmful pick",
                "Mean true gain of the pick",
                "Best true gain in the grid",
                "Pick then passes at 3,500",
            ),
            [
                (
                    world,
                    f"{size:,}",
                    f"{harmful(world, size):.1%}",
                    f"{statistics.fmean(picks(world, size)):+.5f}",
                    f"{max(true_gain[world, label(change)] for change in GRID):+.5f}",
                    f"{rate(found['retune', world, group, 'fit', size]):.1%}",
                )
                for world in worlds
                for size in FIT_SIZES
            ],
        ),
        "## Variety of clubs",
        "",
    ]
    spread = {
        world.clubs: max(
            statistics.stdev(
                row.estimate
                for row in found["variety", world.name, group, f"mean {label(change)}", 3500]
            )
            for change in EDGES
        )
        for world in VARIETY_WORLDS
    }
    lines += [
        f"The least number of clubs at which a measured gain varies by at most {SPREAD_BAR} (SD) "
        "between leagues, for the change that varies most: "
        f"**{smallest(VARIETY_CLUBS, lambda count: spread[count] <= SPREAD_BAR)}**.",
        "",
        *_table(("Clubs", "Largest SD"), [(str(c), f"{spread[c]:.5f}") for c in VARIETY_CLUBS]),
        "## The check before official ratings",
        "",
    ]
    gate_worlds = sorted({key[1] for key in found if key[0] == "gate"})
    top = max(GATE_SIZES)
    for one in GATE_GROUPS:

        def gate(world: str, what: str, size: int, name: str = one.name) -> list[Row]:
            return found["gate", world, name, what, size]

        sound = [
            world
            for world in gate_worlds
            if abs(_mean(gate(world, "bias", top))) < SMALL_BIAS
            and _mean(gate(world, "lead over Elo", top)) >= 0
        ]

        def often(size: int, among: Sequence[str] = sound, read: Callable = gate) -> bool:
            return bool(among) and all(
                rate(read(world, "both", size)) >= POWER_BAR for world in among
            )

        lines += [
            f"### {one.name.capitalize()}",
            "",
            f"The least size that passes a sound engine in at least {POWER_BAR:.0%} of leagues: "
            f"**{smallest(GATE_SIZES, often)}** matches. The engine is sound in {len(sound)} of "
            f"{len(gate_worlds)} worlds ({', '.join(sound) or 'none'}).",
            "",
            *_table(
                ("World", "Matches", "Mean bias", "Bias +/-", "Lead +/-", "Bias", "Elo", "Both"),
                [
                    (
                        world,
                        f"{size:,}",
                        f"{_mean(gate(world, 'bias', size)):+.4f}",
                        f"{_half(gate(world, 'bias', size)):.4f}",
                        f"{_half(gate(world, 'lead over Elo', size)):.4f}",
                        *(
                            f"{rate(gate(world, what, size)):.1%}"
                            for what in ("bias", "lead over Elo", "both")
                        ),
                    )
                    for world in gate_worlds
                    for size in GATE_SIZES
                ],
            ),
            f"How often a K change with a true loss of {LEAST_GAIN} or more is caught as clearly "
            "worse:",
            "",
            *_table(
                ("World", "Change", "True gain", *(f"{size:,}" for size in GATE_SIZES)),
                [
                    (
                        world,
                        name,
                        f"{_mean(gate(world, name, top)):+.5f}",
                        *(f"{rate(gate(world, name, size)):.1%}" for size in GATE_SIZES),
                    )
                    for world in gate_worlds
                    for name in (f"harm {label((k, 1.0))}" for k in (0.8, 1.2))
                    if _mean(gate(world, name, top)) <= -LEAST_GAIN
                ],
            ),
        ]
    return "\n".join(lines).rstrip() + "\n"


def _half(rows: Sequence[Row]) -> float:
    return statistics.fmean(row.half_width for row in rows)


def csv_files(rows: Sequence[Row]) -> dict[str, str]:
    lines = ["part,world,group,what,size,leagues,mean,sd,half_width,pass_rate"]
    for (part, world, group, what, size), members in sorted(cells(rows).items()):
        decided = "" if members[0].passed is None else f"{rate(members):.4f}"
        sd = statistics.pstdev(row.estimate for row in members)
        lines.append(
            f'{part},"{world}",{group},"{what}",{size},{len(members)},'
            f"{_mean(members):.6f},{sd:.6f},{_half(members):.6f},{decided}"
        )
    return {CSV_NAMES[0]: "\n".join(lines) + "\n"}
