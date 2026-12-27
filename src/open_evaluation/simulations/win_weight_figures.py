# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figures of the study of win_weight and bridge matches."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .gaming import ROUNDS
from .pool_leagues import Way
from .win_weight_report import FIGURE_WORLDS, GAP_FIGURE, MARK, THROW_FIGURE
from .win_weight_study import (
    BRIDGE_CONTROLS,
    BRIDGE_SETTINGS,
    BRIDGES,
    K_CONTROLS,
    PRESENT,
    WIN_SETTINGS,
    WIN_WEIGHT,
    WinWeightResults,
)

# The colours of figures.py. Every series has its own line style or shade too.
_SURFACE = "#fcfcfb"
_INK = "#52514e"
_MUTED = "#898781"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
_BLUE, _ORANGE, _GREEN = "#2a78d6", "#eb6834", "#1baf7a"
_EXCEPTIONS = {own.name for own in (*WIN_SETTINGS, *BRIDGE_SETTINGS) if own.exception}


@dataclass(frozen=True)
class _Line:
    colour: str
    style: str | tuple[int, tuple[int, ...]] = "-"


# Darker for a higher win_weight. The other values are in the CSV file.
_THROW_LINES = {
    PRESENT: _Line(_INK),
    "win_weight 0.10": _Line("#86b6ef"),
    "win_weight 0.30": _Line(_BLUE),
    "win_weight 1.00": _Line("#104281"),
    K_CONTROLS[0].name: _Line(_ORANGE, "--"),
    K_CONTROLS[1].name: _Line(_ORANGE, ":"),
}


def _gap_lines(rule: str) -> dict[str, _Line]:
    """The rule, its control and the ceiling with the same factor. The colour is by kind."""
    lines = {
        PRESENT: _Line(_INK),
        rule: _Line(_BLUE),
        BRIDGE_CONTROLS[rule]: _Line(_ORANGE, "--"),
    }
    ceiling = rule.replace("bridges", "true cross-pool")
    if ceiling in {own.name for own in BRIDGE_SETTINGS}:
        lines[ceiling] = _Line(_GREEN, "-.")
    return lines


def _panels(count: int, title: str, x: str, y: str) -> tuple[Figure, list[Axes]]:
    fig = Figure(figsize=(4.4 * count, 4.6), facecolor=_SURFACE)
    axes = list(fig.subplots(1, count, sharey=True, squeeze=False)[0])
    for ax in axes:
        ax.set_facecolor(_SURFACE)
        ax.grid(True, color=_GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(_AXIS)
        ax.tick_params(colors=_INK, labelsize=8, labelleft=True)
        ax.axhline(0, color=_AXIS, linewidth=1)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel(x, fontsize=9, color=_INK)
    axes[0].set_ylabel(y, fontsize=9, color=_INK)
    fig.suptitle(title, fontsize=11, color=_INK)
    return fig, axes


def _draw(
    ax: Axes, lines: Mapping[str, _Line], curves: Mapping[str, Sequence[float]], first: int
) -> None:
    for name, line in lines.items():
        values = curves[name]
        ax.plot(
            range(first, first + len(values)),
            values,
            color=line.colour,
            linestyle=line.style,
            linewidth=2,
            label=f"{name} {MARK}" if name in _EXCEPTIONS else name,
        )


def _finish(fig: Figure) -> Figure:
    """The note on the mark, under everything."""
    fig.text(
        0.5,
        0.02,
        f"{MARK}: needs an approved exception",
        ha="center",
        fontsize=8.5,
        color=_INK,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return fig


def _legend(ax: Axes, columns: int) -> None:
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.16),
        ncol=columns,
        frameon=False,
        fontsize=8,
        labelcolor=_INK,
    )


def thrown_matches(results: WinWeightResults) -> Figure:
    """The thrower's gap after each match from the first thrown one on, for each way."""
    world = FIGURE_WORLDS[THROW_FIGURE]
    fig, axes = _panels(
        len(Way),
        f"How far the thrower's rating is below the honest twin's, in the world '{world}'\n"
        "(mean over the test leagues, own stretch; dashed upright line: the last thrown match)",
        "Match of the thrower, from the first thrown one",
        "Gap to the twin",
    )
    last = results.sizes.season.thrown * ROUNDS
    for ax, way in zip(axes, Way, strict=True):
        curves = {
            row.setting: row.means
            for row in results.curves
            if (row.part, row.world, row.way) == (WIN_WEIGHT.name, world, way)
        }
        ax.axvline(last, color=_MUTED, linewidth=1, linestyle=(0, (4, 3)))
        _draw(ax, _THROW_LINES, curves, first=1)
        ax.set_title(way, fontsize=10, color=_INK)
    _legend(axes[1], 3)
    return _finish(fig)


def gap_by_night(results: WinWeightResults) -> Figure:
    """The gap error after each night with cross-pool matches, for each factor."""
    world = FIGURE_WORLDS[GAP_FIGURE]
    fig, axes = _panels(
        len(BRIDGE_CONTROLS),
        f"The gap error between the pools after each night, in the world '{world}'\n"
        "(mean over the test leagues; lower is better)",
        "Night",
        "Gap error",
    )
    curves = {
        row.setting: row.means
        for row in results.curves
        if (row.part, row.world) == (BRIDGES.name, world)
    }
    for ax, rule in zip(axes, BRIDGE_CONTROLS, strict=True):
        _draw(ax, _gap_lines(rule), curves, first=results.sizes.season.event)
        ax.set_title(f"Factor {rule.partition(' ')[2]}", fontsize=10, color=_INK)
        _legend(ax, 2)
    axes[0].set_ylim(bottom=0)
    return _finish(fig)


def draw_win_weight_figures(results: WinWeightResults, folder: Path) -> list[str]:
    """Write every figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    figures: dict[str, Callable[[WinWeightResults], Figure]] = {
        THROW_FIGURE: thrown_matches,
        GAP_FIGURE: gap_by_night,
    }
    for name, draw in figures.items():
        with (folder / name).open("xb") as file:
            draw(results).savefig(file, dpi=120, format="png")
    return list(figures)
