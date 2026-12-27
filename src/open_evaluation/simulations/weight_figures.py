# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figure of the study of the team weight: one panel for each true weight."""

from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter

from .weight_report import FIGURE
from .weight_study import FALSE_ALARM_BAR, Decider, WeightResults, offer_rows

# The colours of figures.py. Each world has its own marker and line style too.
_SURFACE = "#fcfcfb"
_INK = "#52514e"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
_STYLES = (
    {"color": "#2a78d6", "marker": "o", "linestyle": "-"},
    {"color": "#eb6834", "marker": "s", "linestyle": "--"},
    {"color": "#1baf7a", "marker": "^", "linestyle": "-"},
    {"color": "#eda100", "marker": "D", "linestyle": "--"},
    {"color": "#e87ba4", "marker": "v", "linestyle": "-"},
    {"color": "#008300", "marker": "P", "linestyle": "--"},
    {"color": "#6a4ce2", "marker": "X", "linestyle": ":"},
)
_LEAST_TOP = 0.10  # of the panel with the bar, so that the bar never lies at its edge


def offered_values(results: WeightResults) -> Figure:
    """How often a value was offered, by the number of matches, with a line for each world."""
    if len(results.worlds) > len(_STYLES):
        raise ValueError("every world needs a line style of its own")
    rates = {
        (row.world, row.weight, row.size): row.rate.share
        for row in offer_rows(results)
        if row.decider is Decider.TWO_WAY
    }
    sizes = results.sizes.matches
    fig = Figure(figsize=(4.4 * len(results.weights), 5.0), facecolor=_SURFACE)
    axes = fig.subplots(1, len(results.weights), squeeze=False)[0]
    for ax, weight in zip(axes, results.weights, strict=True):
        ax.set_facecolor(_SURFACE)
        ax.grid(True, color=_GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(_AXIS)
        ax.tick_params(colors=_INK, labelsize=8)
        lines = [
            ax.plot(
                sizes,
                [rates[world.name, weight, size] for size in sizes],
                label=world.name,
                linewidth=2,
                markersize=7,
                markeredgecolor=_SURFACE,
                markeredgewidth=0.8,
                clip_on=False,
                **style,
            )[0]
            for world, style in zip(results.worlds, _STYLES, strict=False)
        ]
        title, top = f"True weight {weight}", 1.0
        if weight in results.nothing:
            # False alarms are rare beside the other rates, and are to be read against the bar.
            title += f" (own scale, dashed line at {FALSE_ALARM_BAR:.0%})"
            top = max(_LEAST_TOP, *(max(line.get_ydata()) for line in lines))
            ax.axhline(FALSE_ALARM_BAR, color=_INK, linewidth=1.2, linestyle=(0, (4, 3)))
        ax.set_ylim(-0.02 * top, 1.04 * top)
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=None))
        ax.set_xscale("log")
        ax.set_xticks(sizes, [f"{size:,}" for size in sizes])
        ax.minorticks_off()
        ax.set_title(title, fontsize=10, color=_INK)
        ax.set_xlabel("Matches that can be scored", fontsize=9, color=_INK)
    axes[0].set_ylabel("Leagues with an offered value", fontsize=9, color=_INK)
    fig.suptitle("How often a value was offered, by the number of matches", fontsize=11, color=_INK)
    fig.legend(
        handles=lines,
        loc="lower center",
        ncol=4,
        frameon=False,
        fontsize=8.5,
        labelcolor=_INK,
        handlelength=3.5,
    )
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    return fig


def draw_weight_figures(results: WeightResults, folder: Path) -> list[str]:
    """Write the figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    with (folder / FIGURE).open("xb") as file:
        offered_values(results).savefig(file, dpi=120, format="png")
    return [FIGURE]
