# SPDX-License-Identifier: AGPL-3.0-or-later
"""The figures of the study of self-reported matches: the main measure, with its intervals."""

from collections.abc import Callable, Sequence
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.figure import Figure

from .noisy_league import OUTSIDERS
from .self_reported import (
    CONTROLLED,
    PRESENT,
    REPEATS,
    WEIGHTS,
    SelfReportedResults,
    control_name,
    weight_name,
)
from .study import BASES, MATERIAL, ContrastRow
from .study_report import figure_name

# The colours of figures.py. Each series has its own marker too.
_SURFACE = "#fcfcfb"
_INK = "#52514e"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
_FIRST = {"color": "#2a78d6", "marker": "o"}
_SECOND = {"color": "#eb6834", "marker": "s"}
_POINTS = {
    "markersize": 5,
    "markeredgecolor": _SURFACE,
    "markeredgewidth": 0.6,
    "elinewidth": 1.2,
}
_PRESENT_WEIGHT = 0.40
_WEIGHTS = (0.10, 0.20, 0.30, 0.50, 0.60, 0.75, 0.90, 1.00)


def _grid(
    rows: Sequence[str], columns: Sequence[str], size: tuple[float, float]
) -> tuple[Figure, dict[tuple[str, str], Axes]]:
    """Panels with one scale, of which those without a world stay hidden."""
    width, height = size
    fig = Figure(figsize=(1.6 + width * len(columns), 1.2 + height * len(rows)), facecolor=_SURFACE)
    axes = fig.subplots(len(rows), len(columns), sharex=True, sharey=True, squeeze=False)
    found = {}
    for row, line in zip(rows, axes, strict=True):
        for column, ax in zip(columns, line, strict=True):
            ax.set_visible(False)
            ax.set_facecolor(_SURFACE)
            ax.grid(True, color=_GRID, linewidth=0.6)
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines[["left", "bottom"]].set_color(_AXIS)
            ax.tick_params(colors=_INK, labelsize=8)
            ax.set_title(f"{column}\n{row}", fontsize=8, color=_INK)
            found[column, row] = ax
    return fig, found


def _finish(fig: Figure, ax: Axes, title: str, x: str, y: str) -> None:
    """One legend and one name for each axis, for all panels."""
    handles, labels = ax.get_legend_handles_labels()
    height = fig.get_figheight()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=len(labels),
        frameon=False,
        fontsize=9,
        labelcolor=_INK,
    )
    fig.suptitle(title, fontsize=11, color=_INK)
    fig.supxlabel(x, fontsize=9, color=_INK, y=0.32 / height)
    if y:
        fig.supylabel(y, fontsize=9, color=_INK)
    fig.tight_layout(rect=(0, 0.35 / height, 1, 1))


def _split(world: str) -> tuple[str, str]:
    first, _, second = world.partition(": ")
    return first, second


def _rows(results: SelfReportedResults, part: str) -> list[ContrastRow]:
    """The main measure of a part."""
    return [row for row in results.study.contrasts if row.part == part and not row.second]


def _estimates(rows: Sequence[ContrastRow]) -> list[float]:
    return [row.corrected.estimate for row in rows]


def _errors(rows: Sequence[ContrastRow]) -> list[list[float]]:
    return [
        [row.corrected.estimate - row.corrected.low for row in rows],
        [row.corrected.high - row.corrected.estimate for row in rows],
    ]


def weights(results: SelfReportedResults, base: str) -> Figure:
    """The difference at each self-reported weight, and that of the controls."""
    rows = [row for row in _rows(results, WEIGHTS) if row.base == base]
    names = [_split(row.world) for row in rows]
    columns, lines = (list(dict.fromkeys(name)) for name in zip(*names, strict=True))
    fig, panels = _grid(lines, columns, (1.9, 2.3))
    for (column, line), ax in panels.items():
        here = {row.setting: row for row in rows if _split(row.world) == (column, line)}
        if not here:
            continue
        ax.set_visible(True)
        ax.axhline(0, color=_AXIS, linewidth=1)
        for edge in (-MATERIAL, MATERIAL):
            ax.axhline(edge, color=_INK, linewidth=0.8, linestyle=(0, (6, 4)))
        own = [here[weight_name(weight)] for weight in _WEIGHTS]
        controls = [here[control_name(weight)] for weight in CONTROLLED]
        # The present setting differs from itself by 0.
        line = sorted([(_PRESENT_WEIGHT, 0.0), *zip(_WEIGHTS, _estimates(own), strict=True)])
        ax.plot(*zip(*line, strict=True), color=_FIRST["color"], linewidth=1.5)
        ax.errorbar(
            _WEIGHTS,
            _estimates(own),
            yerr=_errors(own),
            label="Self-reported weight",
            linestyle="none",
            **_FIRST,
            **_POINTS,
        )
        ax.errorbar(
            # Beside the weight, so that the two intervals can be told apart.
            [weight + 0.03 for weight in CONTROLLED],
            _estimates(controls),
            yerr=_errors(controls),
            label="Control: all weights changed, same mean weight (drawn just right of it)",
            linestyle="none",
            **_SECOND,
            **_POINTS,
        )
        ax.plot(
            [_PRESENT_WEIGHT],
            [0],
            label="Present setting",
            linestyle="none",
            marker="D",
            markersize=5,
            color=_INK,
        )
    _finish(
        fig,
        next(ax for ax in panels.values() if ax.get_visible()),
        f"Weight of self-reported matches, base settings {base} (bars: corrected intervals; "
        f"dashed: {MATERIAL:g} either way)",
        "Weight of a self-reported match",
        "Difference in Brier score (above 0 favours the setting)",
    )
    return fig


def repeats(results: SelfReportedResults, *, inside: bool) -> Figure:
    """The difference of each setting of the repeat limit, under both bases."""
    rows = [row for row in _rows(results, REPEATS) if (row.place != OUTSIDERS) == inside]
    names = [_split(row.world) for row in rows]
    columns, lines = (list(dict.fromkeys(name)) for name in zip(*names, strict=True))
    settings = list(dict.fromkeys(row.setting for row in rows))
    fig, panels = _grid(lines, columns, (2.2, 2.9))
    for (column, line), ax in panels.items():
        here = [row for row in rows if _split(row.world) == (column, line)]
        if not here:
            continue
        ax.set_visible(True)
        ax.axvline(0, color=_AXIS, linewidth=1)
        for edge in (-MATERIAL, MATERIAL):
            ax.axvline(edge, color=_INK, linewidth=0.8, linestyle=(0, (6, 4)))
        for base, style, offset in zip(BASES, (_FIRST, _SECOND), (-0.18, 0.18), strict=True):
            own = [row for row in here if row.base == base.name]
            ax.errorbar(
                _estimates(own),
                [settings.index(row.setting) + offset for row in own],
                xerr=_errors(own),
                label=base.name,
                linestyle="none",
                **style,
                **_POINTS,
            )
        ax.set_yticks(range(len(settings)), settings)
    first = next(ax for ax in panels.values() if ax.get_visible())
    first.set_ylim(len(settings) - 0.5, -0.5)  # the first setting on top
    where = "inside the group or among all players" if inside else "against outsiders"
    _finish(
        fig,
        first,
        f"Repeat limit, exhibitions {where}\n(bars: corrected intervals; dashed: "
        f"{MATERIAL:g} either way)",
        f"Difference in Brier score from the {PRESENT} setting (above 0 favours the setting)",
        "",
    )
    return fig


def draw_study_figures(results: SelfReportedResults, folder: Path) -> list[str]:
    """Write every figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    figures: dict[str, Callable[[], Figure]] = {
        figure_name(WEIGHTS, 0): lambda: weights(results, BASES[0].name),
        figure_name(WEIGHTS, 1): lambda: weights(results, BASES[1].name),
        figure_name(REPEATS, 0): lambda: repeats(results, inside=True),
        figure_name(REPEATS, 1): lambda: repeats(results, inside=False),
    }
    for name, draw in figures.items():
        figure = draw()
        with (folder / name).open("xb") as file:
            figure.savefig(file, dpi=120, format="png")
    return list(figures)
