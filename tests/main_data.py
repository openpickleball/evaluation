# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cycles of side-out doubles with chosen chances and shares, and what a report shows of them."""

import csv
import io
from collections.abc import Mapping, Sequence
from dataclasses import replace

from open_engine import Match

from conftest import engine_match
from few_matches import Published
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import Rule
from open_evaluation.engine_run import Prediction
from score_data import records_of
from segment_data import Played, cycle

LOCKED, DEFAULTS, CANDIDATE = "Locked release", "Engine defaults", "Candidate"
MANY = 120
# How many matches stand out, and whether there are numbers then.
CASES = [(0, True), (1, False), (19, False), (20, True)]
# A rounding error, and a gap just inside and just outside the limit of one millionth.
ROUNDING, INSIDE, OUTSIDE = 1e-12, 9e-7, 1.1e-6
BY_FAVOURITE = {"accuracy", "favourite_bias"}

type Chances = Sequence[float | None]


def varied(number: int) -> float:
    return 0.55 + 0.003 * number


def main_cycle(
    locked: Sequence[float],
    default: Chances,
    candidate: Chances | None = None,
    *,
    shares: Mapping[str, Sequence[float]] | None = None,
    turned: bool = False,
    rule: Rule = "parameter-set",
) -> CycleData:
    """A cycle with these chances of the scored matches. None means that a side declined one.

    shares has expected shares by the name of the side. Those that it leaves out all differ from
    each other, and team A is the favourite in all of them.
    """
    played = [
        Played(
            chance=ours,
            default=theirs,
            candidate=None if candidate is None else candidate[n],
            won=(n % 3 > 0) is not turned,
        )
        for n, (ours, theirs) in enumerate(zip(locked, default, strict=True))
    ]
    data = cycle(played, "none" if candidate is None else rule)
    given = {"locked": [0.6] * MANY, "default": [0.65] * MANY, "candidate": [0.7] * MANY}
    given |= shares or {}
    sides = {}
    for name, own in given.items():
        if (side := getattr(data, name)) is not None:
            sides[name] = {
                **side,
                **{
                    match.match_id: replace(side[match.match_id], expected=share)
                    for match, share in zip(data.scored, own, strict=False)
                    if match.match_id in side
                },
            }
    return replace(data, **sides)


def with_new_players(
    data: CycleData, locked: Sequence[float], default: Sequence[float], *, turned: bool = False
) -> CycleData:
    """The cycle with more matches, whose players never played before. They are not scored.

    The expected shares have the favourites of the chances, and all differ between the systems.
    """
    newer = [_newer(number, (number % 3 > 0) is not turned) for number in range(len(locked))]
    sides = {}
    for name, chances, shift in (
        ("locked", locked, 0),
        ("default", default, 0.01),
        ("candidate", locked, 0.02),
    ):
        if (side := getattr(data, name)) is not None:
            own = {
                match.match_id: Prediction(
                    match.match_id, (0.55 if chance > 0.5 else 0.45) + shift, chance
                )
                for match, chance in zip(newer, chances, strict=True)
            }
            sides[name] = {**side, **own}
    return replace(data, records=(*data.records, *records_of(newer)), **sides)


def _newer(number: int, won: bool) -> Match:
    first = 100 + 4 * number
    return engine_match(
        5000 + number,
        day=12 + number % 20,
        a=(first, first + 1),
        b=(first + 2, first + 3),
        games=((11, 5),) if won else ((5, 11),),
    )


def calls(many: int, near: float) -> list[float]:
    """Chances of which this many stand out. The others are this near to an even call."""
    return [varied(n) if n < many else 0.5 + near * (-1) ** n for n in range(MANY)]


def near_to(ours: Sequence[float], many: int, near: float, apart: float = 0.05) -> list[float]:
    """Numbers that are this near to the given ones, but for so many of their places."""
    return [one + (apart if n < many else near) for n, one in enumerate(ours)]


def turned_in(ours: Sequence[float], many: int) -> list[float]:
    """Chances or shares with another favourite in the first so many, and all of them apart."""
    return [0.99 - one if n < many else one + 0.02 for n, one in enumerate(ours)]


# What the public files show.


def lines(found: Published, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(found.files[name])))


def withheld_of(found: Published, system: str) -> set[str]:
    """The metrics of a system whose value is an empty cell in rows.csv or differences.csv."""
    own = [
        line
        for name in ("rows.csv", "differences.csv")
        for line in lines(found, name)
        if line["row"] == system
    ]
    assert own
    shown = {line["metric"] for line in own if line["value"]}
    hidden = {line["metric"] for line in own if not line["value"]}
    # A metric is withheld wherever it is, or nowhere.
    assert not shown & hidden
    return hidden


ALL_METRICS = {"brier", "log_loss", "accuracy", "share_mse", "share_mae", "favourite_bias"}


def withheld_in_group(found: Published, group: str) -> set[tuple[str, str]]:
    """The sides and measures of an experience group that are withheld."""
    return {
        (line["side"], line["measure"])
        for line in lines(found, "information.csv")
        if (line["table"], line["group"]) == ("experience", group) and not line["value"]
    }


def empty_cells(found: Published) -> set[tuple[str, ...]]:
    """Every row of the CSV files with a count and no number, by its names."""
    return {
        (name, *(line.get(key) or "" for key in ("set", "row", "metric", "difference")))
        + tuple(line.get(key) or "" for key in ("table", "group", "side", "measure", "hidden"))
        for name in ("rows.csv", "differences.csv", "information.csv")
        if name in found.files
        for line in lines(found, name)
        if not line["value"]
    }
