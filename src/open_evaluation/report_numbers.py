# SPDX-License-Identifier: AGPL-3.0-or-later
"""How a report shows numbers and match types, and what it says where it has no number."""

from collections.abc import Iterable, Sequence

from .information import MIN_MATCHES, Measure
from .intervals import LEAST_SHOWN_DATES, Interval
from .report_text import table
from .rows import Estimate, Row

NO_INTERVAL = "no interval"
NO_MATCHES = "no matches"
FEW_MATCHES = f"fewer than {MIN_MATCHES} matches"
WITHHELD = "withheld"
# What a part with intervals says of the ones that are not there.
FEW_DATES = (
    f"This report shows no interval on fewer than {LEAST_SHOWN_DATES} dates, because its ends "
    "could give away the results of single matches."
)

METRICS = {
    "brier": "Brier score",
    "log_loss": "Log loss",
    "accuracy": "Accuracy",
    "share_mse": "Point-share mean squared error",
    "share_mae": "Point-share mean absolute error",
    "favourite_bias": "Favourite-side point-share bias",
}
MATCH_TYPES = {
    "tournament": "Tournament",
    "league": "League",
    "rec_verified": "Club or other verified play",
    "self_reported": "Self-reported",
}
SIGNED_METRICS = frozenset({"favourite_bias"})


def number(value: float, *, signed: bool = False) -> str:
    """Four decimals. A number that rounds to zero has no sign."""
    text = f"{value:+.4f}" if signed else f"{value:.4f}"
    return text if float(text) else "0.0000"


def percent(share: float) -> str:
    return f"{100 * share:.1f}%"


def interval(found: Interval | None, *, signed: bool = False) -> str:
    if found is None:
        return NO_INTERVAL
    return f"[{number(found.low, signed=signed)}, {number(found.high, signed=signed)}]"


def value(one: Estimate, *, signed: bool = False) -> str:
    if one.withheld:
        return WITHHELD
    return NO_MATCHES if one.value is None else number(one.value, signed=signed)


def two_way(one: Estimate, *, signed: bool = False) -> str:
    """The value with its two-way interval, in one cell."""
    if one.value is None:
        return value(one)
    link = " " if one.two_way is not None else ", "
    return f"{value(one, signed=signed)}{link}{interval(one.two_way, signed=signed)}"


def by_date(one: Estimate, *, signed: bool = False) -> str:
    return value(one) if one.value is None else interval(one.by_date, signed=signed)


def measure(found: Measure, *, signed: bool = False) -> str:
    """The value and its two-way interval, or why the group has none."""
    if found.withheld:
        return WITHHELD
    if found.estimate.matches and found.estimate.value is None:
        return FEW_MATCHES
    return two_way(found.estimate, signed=signed)


def count(many: int, one: str, more: str | None = None) -> str:
    """A number with its noun, for example "1 match" and "2 matches"."""
    return f"{many} {one if many == 1 else more or f'{one}s'}"


def named_cycles(cycles: Sequence[int]) -> str:
    """For example "cycle 1" and "cycles 1, 2 and 3"."""
    if len(cycles) == 1:
        return f"cycle {cycles[0]}"
    *most, last = map(str, cycles)
    return f"cycles {', '.join(most)} and {last}"


def metric_table(rows: Iterable[Row], metric: str) -> str:
    """A metric of each row, and its difference to the locked release, with both intervals."""
    return table(
        (
            "Row",
            f"{METRICS[metric]}, two-way interval",
            "Date interval",
            "Row minus locked release, two-way interval",
            "Date interval",
        ),
        [(row.name, *_metric_cells(row, metric)) for row in rows],
    )


def _metric_cells(row: Row, metric: str) -> tuple[str, ...]:
    if metric not in row.metrics:
        return ("not defined",) * 4
    score = (two_way(row.metrics[metric]), by_date(row.metrics[metric]))
    if metric not in row.differences:
        return (*score, "reference", "reference")
    found = row.differences[metric]
    return (*score, two_way(found, signed=True), by_date(found, signed=True))
