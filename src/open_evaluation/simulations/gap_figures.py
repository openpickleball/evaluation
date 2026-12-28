# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figure of the study of a rating gap: the median error in each cell, at each size."""

from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from .gap_report import FIGURE
from .gap_study import ERROR_BAR, GapResults, Recovery, cell_rows

# The colours of figures.py. Each size has its own marker too.
_SURFACE = "#fcfcfb"
_INK = "#52514e"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
_STYLES = ({"color": "#2a78d6", "marker": "o"}, {"color": "#eb6834", "marker": "s"})
_APART = 0.17  # of a row, between its middle and a mark


def errors_by_cell(results: GapResults) -> Figure:
    """A row for each cell, with the median error and its interval at each size."""
    sizes = results.sizes.matches
    if len(sizes) != len(_STYLES):
        raise ValueError("every size needs a style of its own")
    fig = Figure(figsize=(9.0, 1.9 + 0.36 * len(results.cells)), facecolor=_SURFACE)
    ax = fig.subplots()
    ax.set_facecolor(_SURFACE)
    ax.grid(True, axis="x", color=_GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(_AXIS)
    ax.tick_params(colors=_INK, labelsize=8.5, left=False)
    bar = 100 * ERROR_BAR
    ax.axvspan(-bar, bar, color=_GRID, alpha=0.7, linewidth=0)
    ax.axvline(0, color=_AXIS, linewidth=1)
    # So that the band is seen whole, wherever the errors lie.
    ax.plot([-1.5 * bar, 1.5 * bar], [0, 0], alpha=0)
    places = {cell: at for at, cell in enumerate(results.cells)}
    for row in cell_rows(results):
        at = sizes.index(row.size)
        style = _STYLES[at]
        y = places[row.cell] + (2 * at - 1) * _APART
        if row.error is None:
            text = f"no result at {row.size:,}"
            ax.text(0, y, text, fontsize=7, color=_INK, ha="center", va="center")
            continue
        if row.interval is not None:
            ends = [100 * row.interval.low, 100 * row.interval.high]
            ax.plot(ends, [y, y], color=style["color"], linewidth=2, solid_capstyle="round")
        ax.plot(
            [100 * row.error],
            [y],
            linestyle="none",
            markersize=7,
            markeredgewidth=1.4,
            fillstyle="none" if row.recovery is Recovery.NOT_PRECISE else "full",
            gid=str(row.size),
            **style,
        )
    ax.set_yticks(range(len(results.cells)), [cell.name for cell in results.cells])
    ax.set_ylim(len(results.cells) - 0.4, -0.6)
    ax.set_xlabel("Measured share minus true share, in percentage points", fontsize=9, color=_INK)
    fig.suptitle(
        "Median error of the measured share, with its 95% interval", fontsize=11, color=_INK
    )
    marks = [
        Line2D([], [], linestyle="none", markersize=7, label=f"{size:,} usable matches", **style)
        for size, style in zip(sizes, _STYLES, strict=True)
    ]
    marks += [
        Line2D(
            [],
            [],
            linestyle="none",
            markersize=7,
            marker="o",
            color=_INK,
            fillstyle="none",
            label="empty: not precise",
        ),
        Patch(color=_GRID, label=f"within {bar:g} points"),
    ]
    fig.legend(
        handles=marks, loc="lower center", ncol=4, frameon=False, fontsize=8.5, labelcolor=_INK
    )
    fig.tight_layout(rect=(0, 0.35 / fig.get_figheight(), 1, 1))
    return fig


def draw_gap_figures(results: GapResults, folder: Path) -> list[str]:
    """Write the figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    with (folder / FIGURE).open("xb") as file:
        errors_by_cell(results).savefig(file, dpi=120, format="png")
    return [FIGURE]
