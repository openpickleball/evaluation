# SPDX-License-Identifier: AGPL-3.0-or-later
"""The two figures of a cycle's report, as SVG whose text is text.

So the identifier and wording checks read what a figure says. The same results give
the same bytes on every run, because score.json names each file by its sha256.
"""

import io
from collections.abc import Sequence

import matplotlib
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from .information import BinTable
from .report_numbers import WITHHELD, interval, number
from .rows import Estimate, Row

RELIABILITY_SVG = "reliability.svg"
DIFFERENCES_SVG = "differences.svg"

_SURFACE = "#ffffff"
_INK = "#191919"
_SOFT_INK = "#666666"
_GRID = "#e7e7e7"
_AXIS = "#c3c2b7"
_SERIES = "#257de0"  # each figure has one series, so it needs no legend
_MARKER = 8
# A row this many times as far from zero as every other one would flatten them all.
_OFF_SCALE = 3
_STYLE = {
    "svg.fonttype": "none",
    "svg.hashsalt": "open-evaluation",
    "font.family": ["DejaVu Sans", "sans-serif"],  # matplotlib brings the first one
    "font.size": 9,
    "text.color": _INK,
    "axes.unicode_minus": False,
}


def draw_figures(
    reliability: BinTable, rows: Sequence[Row], status: str | None = None
) -> dict[str, str]:
    """Both figures by file name. reliability has the locked release's win probabilities.

    status is a line below each title, for a run that is not the cycle's locked one.
    """
    # A settings file on this machine must not change what is published.
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        matplotlib.rcParams.update(_STYLE)
        return {
            RELIABILITY_SVG: _svg(
                reliability_figure(reliability, status), "Predicted and observed win rate"
            ),
            DIFFERENCES_SVG: _svg(
                differences_figure(rows, status), "Brier score of each row minus the locked release"
            ),
        }


def _svg(figure: Figure, title: str) -> str:
    out = io.StringIO()
    figure.savefig(out, format="svg", metadata={"Title": title, "Date": None, "Creator": None})
    return out.getvalue()


def _axes(
    size: tuple[float, float], room: tuple[float, float, float, float]
) -> tuple[Figure, Axes]:
    """A figure with one plot. room is the plot's left, bottom, width and height."""
    figure = Figure(figsize=size, facecolor=_SURFACE)
    ax = figure.add_axes(room)
    ax.set_facecolor(_SURFACE)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(_AXIS)
    ax.tick_params(color=_AXIS, labelcolor=_SOFT_INK)
    return figure, ax


def reliability_figure(found: BinTable, status: str | None = None) -> Figure:
    """Each bin's mean prediction against what happened, and its number of matches above."""
    height = 6.2 + _status_room(status)
    figure, ax = _axes((6.4, height), (0.12, 0.62 / height, 0.84, 4.59 / height))
    ax.grid(True, color=_GRID, linewidth=0.75)
    ax.plot([0, 1], [0, 1], color=_SOFT_INK, linewidth=1.5, dashes=(6, 4))
    for row in found.bins:
        one = row.bin
        if row.interval is not None:
            ends = [row.interval.low, row.interval.high]
            ax.plot([one.predicted] * 2, ends, color=_SERIES, linewidth=2)
        _dot(ax, one.predicted, one.observed)
    counts = {round(row.bin.lower * 10): row.bin.count for row in found.bins}
    above = ax.get_xaxis_transform()
    for index in range(10):
        count = counts.get(index, 0)
        color = _INK if count else _SOFT_INK
        ax.text(index / 10 + 0.05, 1.02, str(count), transform=above, ha="center", color=color)
    ax.text(0, 1.065, "Matches in each bin", transform=ax.transAxes, color=_SOFT_INK)
    if not found.bins:
        ax.text(0.5, 0.25, "No match was scored", ha="center", color=_INK)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.03, 1.03)
    ticks = [step / 10 for step in range(11)]
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xlabel("Predicted chance that team A wins", color=_SOFT_INK)
    ax.set_ylabel("Share of matches that team A won", color=_SOFT_INK)
    _title(
        figure,
        "Did the predicted chances come true?",
        "Dots on the dashed line are exactly right. "
        + (
            "Bars: 95% date intervals (too narrow)."
            if any(row.interval is not None for row in found.bins)
            else "No bin has an interval."
        ),
        status,
    )
    return figure


def differences_figure(rows: Sequence[Row], status: str | None = None) -> Figure:
    """Each row's paired Brier difference with its two-way interval, around a line at zero."""
    shown = [(row.name, row.differences["brier"]) for row in rows if "brier" in row.differences]
    plot = 0.1 + 0.34 * len(shown)
    height = 1.6 + _status_room(status) + plot
    figure, ax = _axes((7.6, height), (0.29, 0.85 / height, 0.67, plot / height))
    ax.grid(True, axis="x", color=_GRID, linewidth=0.75)
    ax.axvline(0, color=_SOFT_INK, linewidth=1.5, dashes=(6, 4))
    low, high = _scale([one for _, one in shown])
    ax.set_xlim(low, high)
    for place, (_, one) in enumerate(shown):
        _difference(ax, place, one, low, high)
    ax.set_yticks(range(len(shown)), [name for name, _ in shown])
    ax.tick_params(axis="y", length=0, labelcolor=_INK)
    ax.set_ylim(len(shown) - 0.4, -0.6)
    ax.locator_params(axis="x", nbins=7)
    for x, side, text in (
        (0, "left", "Row predicted better"),
        (1, "right", "Locked release predicted better"),
    ):
        ax.text(x, -0.5 / plot, text, transform=ax.transAxes, ha=side, color=_SOFT_INK)
    _title(
        figure,
        "Brier score of each row minus the locked release",
        "Right of the dashed line at zero, the locked release did better. "
        + (
            "Bars: 95% two-way intervals."
            if any(one.two_way is not None for _, one in shown)
            else "No row has an interval."
        ),
        status,
    )
    return figure


def _difference(ax: Axes, place: int, one: Estimate, low: float, high: float) -> None:
    middle = (low + high) / 2
    if one.value is None:
        text = WITHHELD if one.withheld else "no scored match"
        _beside(ax, low, place, text, before=False)
        return
    left, right = _ends(one)
    if not low <= left <= right <= high:
        outward = one.value > 0
        edge = high if outward else low
        ax.plot(
            edge, place, ">" if outward else "<", color=_SERIES, markersize=_MARKER, clip_on=False
        )
        text = number(one.value, signed=True)
        if one.two_way is not None:
            text += f" {interval(one.two_way, signed=True)}"
        _beside(ax, edge, place, f"{text}, off the scale", before=outward)
        return
    if one.two_way is None:
        _beside(ax, one.value, place, "no interval", before=one.value > middle)
    else:
        ax.plot([left, right], [place, place], color=_SERIES, linewidth=2)
    _dot(ax, one.value, place)


def _dot(ax: Axes, x: float, y: float) -> None:
    """A dot with a ring of the surface, so that it stays clear of the lines behind it."""
    ax.plot(
        x,
        y,
        "o",
        color=_SERIES,
        markersize=_MARKER + 2,
        markeredgecolor=_SURFACE,
        markeredgewidth=1.5,
        clip_on=False,
        zorder=3,
    )


def _beside(ax: Axes, x: float, y: float, text: str, *, before: bool) -> None:
    ax.annotate(
        text,
        (x, y),
        xytext=(-10 if before else 10, 0),
        textcoords="offset points",
        ha="right" if before else "left",
        va="center",
        color=_SOFT_INK,
        # The line at zero must not run through the words.
        bbox={"facecolor": _SURFACE, "edgecolor": "none", "pad": 1},
    )


def _ends(one: Estimate) -> tuple[float, float]:
    assert one.value is not None
    return (one.value, one.value) if one.two_way is None else (one.two_way.low, one.two_way.high)


def _scale(found: Sequence[Estimate]) -> tuple[float, float]:
    """The ends of the axis. They hold zero and every row, but for one that is far off."""
    ends = sorted(
        (_ends(one) for one in found if one.value is not None),
        key=lambda pair: max(map(abs, pair)),
    )
    if len(ends) > 1:
        next_reach, reach = (max(map(abs, pair)) for pair in ends[-2:])
        if 0 < _OFF_SCALE * next_reach < reach:
            ends.pop()
    low = min((left for left, _ in ends), default=0.0)
    high = max((right for _, right in ends), default=0.0)
    low, high = min(low, 0.0), max(high, 0.0)
    if low == high:
        return -0.01, 0.01
    room = 0.08 * (high - low)
    return low - room, high + room


def _status_room(status: str | None) -> float:
    """The inches that a figure grows by for its status line."""
    return 0.0 if status is None else 0.2


def _title(figure: Figure, title: str, below: str, status: str | None) -> None:
    """Two or three lines at the top left, at a fixed distance from the edge."""
    height = figure.get_figheight()
    figure.text(0.02, 1 - 0.27 / height, title, fontsize=11, weight="bold", color=_INK)
    if status is not None:
        figure.text(0.02, 1 - 0.47 / height, status, weight="bold", color=_INK)
    figure.text(0.02, 1 - (0.47 + _status_room(status)) / height, below, color=_SOFT_INK)
