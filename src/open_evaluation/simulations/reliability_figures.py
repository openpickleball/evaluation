# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figures of the study of reliability: one panel for each world."""

import math
from collections.abc import Callable
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from .reliability_report import ERROR_FIGURE, STATED_FIGURE
from .reliability_study import (
    BIN_STARTS,
    LEAST_LEAGUES,
    POOLED,
    REGULARS,
    SPECIAL,
    STATED,
    ReliabilityResults,
)

# The colours of figures.py. Each kind of player has its own marker too.
_SURFACE = "#fcfcfb"
_INK = "#52514e"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
_STYLES = {
    REGULARS: {"color": "#2a78d6", "marker": "o"},
    SPECIAL: {"color": "#eb6834", "marker": "s"},
}
_POINTS = {"markersize": 5.5, "markeredgecolor": _SURFACE, "markeredgewidth": 0.6}
_COLUMNS = 4
_BINS = range(len(BIN_STARTS))
_TICKS = [
    *(f"{low}-{high - 1}" for low, high in zip(BIN_STARTS, BIN_STARTS[1:], strict=False)),
    str(BIN_STARTS[-1]),
]


def _panels(results: ReliabilityResults, title: str, y: str) -> tuple[Figure, dict[str, Axes]]:
    """A panel for each world, all with one scale, and one legend."""
    worlds = [*results.scenarios, *results.others]
    rows = math.ceil(len(worlds) / _COLUMNS)
    height = 1.4 + 2.2 * rows
    fig = Figure(figsize=(12, height), facecolor=_SURFACE)
    axes = list(fig.subplots(rows, _COLUMNS, sharex=True, sharey=True, squeeze=False).flat)
    for unused in axes[len(worlds) :]:
        unused.remove()
    for world, ax in zip(worlds, axes, strict=False):
        ax.set_facecolor(_SURFACE)
        ax.grid(True, color=_GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(_AXIS)
        ax.tick_params(colors=_INK, labelsize=8, labelbottom=True)
        ax.set_xticks(_BINS, _TICKS)
        ax.set_title(world, fontsize=9, color=_INK)
    fig.legend(
        [Line2D([], [], linewidth=2, **style, **_POINTS) for style in _STYLES.values()],
        list(_STYLES),
        loc="lower center",
        ncol=len(_STYLES),
        frameon=False,
        fontsize=9,
        labelcolor=_INK,
    )
    fig.suptitle(title, fontsize=11, color=_INK)
    fig.supxlabel("Present label (whole numbers)", fontsize=9, color=_INK, y=0.35 / height)
    fig.supylabel(y, fontsize=9, color=_INK)
    # Room below the panels for the name of the axis, and under it for the legend.
    fig.tight_layout(rect=(0.01, 0.35 / height, 1, 1))
    return fig, dict(zip(worlds, axes, strict=False))


def errors_by_label(results: ReliabilityResults) -> Figure:
    """The mean error in each bin of the present label."""
    fig, panels = _panels(
        results,
        "Mean rating error in each bin of the present label\n(scenarios first, then other "
        f"assumptions; hollow: fewer than {LEAST_LEAGUES} leagues have a reading there)",
        "Mean rating error",
    )
    for world, kind in results.cells:
        style = _STYLES[kind]
        rows = [row for row in results.bins if (row.world, row.kind) == (world, kind)]
        enough, few = [math.nan] * len(rows), [math.nan] * len(rows)
        for row in rows:
            if row.error is not None:
                (few if row.leagues < LEAST_LEAGUES else enough)[row.bin] = row.error
        panels[world].plot(_BINS, enough, linewidth=2, **style, **_POINTS)
        panels[world].plot(
            _BINS,
            few,
            linestyle="none",
            markersize=5.5,
            markerfacecolor=_SURFACE,
            markeredgewidth=1.4,
            **style,
        )
    next(iter(panels.values())).set_ylim(bottom=0)
    return fig


def stated_errors(results: ReliabilityResults) -> Figure:
    """The observed error minus the one that the pooled mapping states."""
    fig, panels = _panels(
        results,
        "Observed error minus the one that the pooled mapping states\n"
        f"(bars: corrected intervals; dashed: {STATED.bar:g} either way; no point: too few "
        "leagues)",
        "Observed minus stated error",
    )
    for ax in panels.values():
        ax.axhline(0, color=_AXIS, linewidth=1)
        for edge in (-STATED.bar, STATED.bar):
            ax.axhline(edge, color=_INK, linewidth=0.8, linestyle=(0, (6, 4)))
    offsets = {REGULARS: -0.12, SPECIAL: 0.12}
    for world, kind in results.cells:
        found = [
            (row.bin + offsets[kind], row.finding.corrected)
            for row in results.stated
            if (row.world, row.kind, row.mapping) == (world, kind, POOLED)
            and row.finding.corrected is not None
        ]
        panels[world].errorbar(
            [at for at, _ in found],
            [own.estimate for _, own in found],
            yerr=[
                [own.estimate - own.low for _, own in found],
                [own.high - own.estimate for _, own in found],
            ],
            linestyle="none",
            elinewidth=1.2,
            **_STYLES[kind],
            **_POINTS,
        )
    return fig


def draw_reliability_figures(results: ReliabilityResults, folder: Path) -> list[str]:
    """Write every figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    figures: dict[str, Callable[[ReliabilityResults], Figure]] = {
        ERROR_FIGURE: errors_by_label,
        STATED_FIGURE: stated_errors,
    }
    for name, draw in figures.items():
        with (folder / name).open("xb") as file:
            draw(results).savefig(file, dpi=120, format="png")
    return list(figures)
