# SPDX-License-Identifier: AGPL-3.0-or-later
"""The seven figures of the report. They hold medians over the replicates, and some bands."""

import math
from collections.abc import Callable, Sequence
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.figure import Figure

from .. import OpenEvalError
from .behavior import (
    ISOLATION_TOLERANCE,
    RECOVERY_BARS,
    SYSTEMS,
    Convergence,
    Drift,
    Isolation,
    RankingRecovery,
)
from .gaming import Carrying, Lopsided, Sandbagging
from .league import MODELS
from .report import bin_label
from .suite import Results
from .summary import Band

_SURFACE = "#fcfcfb"
_INK = "#52514e"
_MUTED = "#898781"
_GRID = "#e1e0d9"
_AXIS = "#c3c2b7"
# Every series has its own line style as well, so that no figure relies on colour alone.
_SERIES = (("#2a78d6", "-"), ("#eb6834", "--"), ("#1baf7a", "-."), ("#eda100", ":"))
_ORDERED = ("#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281")  # light to dark


def _panels(
    count: int, size: tuple[float, float], *, sharey: bool = False
) -> tuple[Figure, list[Axes]]:
    fig = Figure(figsize=size, facecolor=_SURFACE)
    axes = list(fig.subplots(1, count, sharey=sharey, squeeze=False)[0])
    for ax in axes:
        ax.set_facecolor(_SURFACE)
        ax.grid(True, color=_GRID, linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(_AXIS)
        ax.tick_params(colors=_INK, labelsize=8)
    return fig, axes


def _config_panels(configs: Sequence[str]) -> tuple[Figure, dict[str, Axes]]:
    """One panel for each config, with a line at zero."""
    fig, axes = _panels(len(configs), (4.6 * len(configs), 3.8), sharey=True)
    for ax, config in zip(axes, configs, strict=True):
        ax.axhline(0, color=_AXIS, linewidth=1)
        _label(ax, title=config)
    return fig, dict(zip(configs, axes, strict=True))


def _label(ax: Axes, *, x: str = "", y: str = "", title: str = "") -> None:
    if x:
        ax.set_xlabel(x, fontsize=8, color=_INK)
    if y:
        ax.set_ylabel(y, fontsize=8, color=_INK)
    if title:
        ax.set_title(title, fontsize=9, color=_INK)


def _legend_below(
    fig: Figure, ax: Axes, room: float, *, title: str = "", columns: int | None = None
) -> None:
    """One legend for all panels under them, where it covers no data."""
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=columns or len(labels),
        frameon=False,
        fontsize=8,
    )
    if title:
        fig.suptitle(title, fontsize=10, color=_INK)
    fig.tight_layout(rect=(0, room, 1, 1))


def _shades(colours: Sequence[str], count: int, what: str) -> Sequence[str]:
    """The colours, when there is one for every series. A figure leaves none out."""
    if count > len(colours):
        raise OpenEvalError(f"a figure has room for {len(colours)} {what}, not for {count} {what}")
    return colours


def _shade(ax: Axes, x: Sequence[int], bands: Sequence[Band], **style: object) -> None:
    ax.fill_between(x, [b.p10 for b in bands], [b.p90 for b in bands], linewidth=0, **style)


def _medians(bands: Sequence[Band]) -> list[float]:
    return [band.median for band in bands]


def _recovery(recovery: RankingRecovery) -> Figure:
    sizes = list(dict.fromkeys(row.n_players for row in recovery.rows))
    fig, axes = _panels(len(sizes), (3.6 * len(sizes), 3.6), sharey=True)
    for ax, size in zip(axes, sizes, strict=True):
        for bar in RECOVERY_BARS:
            ax.axhline(bar, color=_MUTED, linewidth=0.8, linestyle=":")
            ax.text(1, bar, f" {bar:g}", color=_MUTED, fontsize=7, va="bottom")
        for (system, label), (colour, style) in zip(SYSTEMS.items(), _SERIES, strict=True):
            rows = [r for r in recovery.rows if (r.n_players, r.system) == (size, system)]
            ax.plot(
                [row.matches for row in rows],
                _medians([row.spearman for row in rows]),
                color=colour,
                linestyle=style,
                linewidth=2,
                label=label,
            )
        _label(ax, x="Matches per player", title=f"{size} players")
        ax.set_xlim(0, recovery.max_matches)
    _label(axes[0], y="Median Spearman with true skill")
    axes[0].set_ylim(top=1.0)
    _legend_below(fig, axes[0], 0.08, title="Ranking recovery on simulated pools")
    return fig


def _convergence(convergence: Convergence) -> Figure:
    fig, (left, right) = _panels(2, (9, 3.8))
    for level, (colour, style) in zip(convergence.levels, _SERIES, strict=False):
        rows = [row for row in convergence.curve if row.level == level.level]
        matches = [row.match for row in rows]
        ratings = [row.rating for row in rows]
        line = {"color": colour, "linestyle": style, "linewidth": 2}
        _shade(left, matches, ratings, color=colour, alpha=0.15)
        name = f"{level.level} (true {level.true_skill:g})"
        left.plot(matches, _medians(ratings), label=name, **line)
        left.axhline(level.true_skill, color=colour, linestyle=(0, (1, 2)), linewidth=0.7)
        right.plot(matches, [row.reliability for row in rows], **line)
    _label(
        left,
        x="Newcomer's matches",
        y="Engine rating (median, 10th to 90th)",
        title="Newcomer ratings; thin dotted: true skill",
    )
    _label(
        right,
        x="Newcomer's matches",
        y="Median reliability (0 to 100)",
        title="Engine reliability",
    )
    right.set_ylim(0, 100)
    _legend_below(fig, left, 0.07)
    return fig


def _drift(drift: Drift) -> Figure:
    fig, (left, right) = _panels(2, (9, 3.6))
    colour, other = _SERIES[0][0], _SERIES[1][0]
    weeks = [week.week for week in drift.weekly]
    gaps = [week.gap for week in drift.weekly]
    spreads = [week.rating_sd for week in drift.weekly]
    left.axhline(0, color=_AXIS, linewidth=1)
    _shade(left, weeks, gaps, color=colour, alpha=0.18, label="10th to 90th percentile")
    left.plot(weeks, _medians(gaps), color=colour, linewidth=2, label="Median")
    _label(
        left,
        x="Week",
        y="Mean rating minus mean true skill",
        title="Rating gap over the active pool",
    )
    _shade(right, weeks, spreads, color=colour, alpha=0.18)
    right.plot(weeks, _medians(spreads), color=colour, linewidth=2, label="Rating SD (median)")
    right.axhline(
        drift.true_sd_end.median,
        color=other,
        linestyle="--",
        linewidth=1.5,
        label=f"True-skill SD at week {drift.weeks} (median)",
    )
    _label(right, x="Week", y="SD over the active pool", title="Rating spread")
    for ax in (left, right):
        ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    return fig


def _isolation(isolation: Isolation) -> Figure:
    fig, (ax,) = _panels(1, (7, 3.8))
    ax.axhline(0, color=_AXIS, linewidth=1)
    for edge in (-ISOLATION_TOLERANCE, ISOLATION_TOLERANCE):
        ax.axhline(edge, color=_MUTED, linewidth=0.8, linestyle=":")
    boundary = isolation.nights + 0.5
    ax.axvline(boundary, color=_INK, linewidth=1, linestyle="--")
    ax.text(
        boundary,
        1,
        " cross-pool matches start",
        transform=ax.get_xaxis_transform(),
        va="top",
        fontsize=7,
        color=_INK,
    )
    count = len(isolation.rates)
    colours = _shades(_ORDERED, count, "cross-pool rates")[-count:]
    for rate, colour in zip(isolation.rates, colours, strict=True):
        rows = [row for row in isolation.curve if row.cross == rate.cross]
        ax.plot(
            [row.night for row in rows],
            _medians([row.offset for row in rows]),
            color=colour,
            linewidth=2,
            label=f"{rate.cross} a night",
        )
    _label(
        ax,
        x="Night",
        y="Offset: engine B-A gap minus true gap",
        title="Two pools: offset of the engine's between-pool gap (median)",
    )
    ax.legend(title="Cross-pool matches", frameon=False, fontsize=8, title_fontsize=8)
    fig.tight_layout()
    return fig


def _carrying(carrying: Carrying) -> Figure:
    fractions = sorted({row.fraction for row in carrying.curve})
    colours = _shades(_ORDERED[::2], len(fractions), "carry fractions")
    fig, panels = _config_panels(list(dict.fromkeys(row.config for row in carrying.curve)))
    for config, ax in panels.items():
        for fraction, colour in zip(fractions, colours, strict=False):
            arm = (config, "mean", fraction)
            rows = [r for r in carrying.curve if (r.config, r.model, r.fraction) == arm]
            nights = [row.night for row in rows]
            for player, style, bands in (
                ("W", "-", [row.w_error for row in rows]),
                ("S", "--", [row.s_error for row in rows]),
            ):
                ax.plot(
                    nights,
                    _medians(bands),
                    color=colour,
                    linewidth=2,
                    linestyle=style,
                    label=f"{player}, f = {fraction:g}",
                )
        _label(ax, x="Night")
    first = next(iter(panels.values()))
    _label(first, y="Median error, truth units")
    # A column for each fraction, with W above S.
    title = "Carrying: W (true 3.0) and S (true 4.6), mean truth model"
    _legend_below(fig, first, 0.12, title=title, columns=len(fractions))
    return fig


def _lopsided(lopsided: Lopsided) -> Figure:
    bins = sorted({row.bin for row in lopsided.rows})
    fig, panels = _config_panels(list(dict.fromkeys(row.config for row in lopsided.rows)))
    for config, ax in panels.items():
        for model, (colour, style), marker in zip(MODELS, _SERIES, "os", strict=False):
            arm = (config, model, False)
            residuals = [
                row.residual
                for row in lopsided.rows
                if (row.config, row.model, row.filtered) == arm
            ]
            ax.plot(
                bins,
                [math.nan if residual is None else residual.median for residual in residuals],
                color=colour,
                linestyle=style,
                linewidth=2,
                marker=marker,
                markersize=8,
                label=f"{model} truth model",
            )
        ax.set_xticks(bins, [bin_label(index) for index in bins])
        _label(ax, x="Partner-gap difference, truth units")
    first = next(iter(panels.values()))
    _label(first, y="Median residual (actual minus expected share)")
    _legend_below(fig, first, 0.12, title="Lopsided team's point-share residual")
    return fig


def _sandbagging(sandbagging: Sandbagging) -> Figure:
    start = sandbagging.established_matches + 0.5
    modes = list(dict.fromkeys(row.mode for row in sandbagging.curve))
    fig, panels = _config_panels(list(dict.fromkeys(row.config for row in sandbagging.curve)))
    for config, ax in panels.items():
        ax.axvspan(start, start + sandbagging.tank_matches, color=_GRID, linewidth=0)
        for mode, (colour, style) in zip(modes, _SERIES, strict=False):
            rows = [row for row in sandbagging.curve if (row.config, row.mode) == (config, mode)]
            ax.plot(
                [row.x_match for row in rows],
                _medians([row.error for row in rows]),
                color=colour,
                linestyle=style,
                linewidth=2,
                label=f"{mode} tank",
            )
        _label(ax, x="X's match number (tanked matches shaded)")
    first = next(iter(panels.values()))
    _label(first, y="X's median error, truth units")
    _legend_below(fig, first, 0.12, title="Sandbagging: X (true 4.2)")
    return fig


def draw_figures(results: Results, folder: Path) -> list[str]:
    """Write every figure to an existing folder, and return the file names.

    A file that is already there is never replaced.
    """
    figures: dict[str, Callable[[], Figure]] = {
        "ranking-recovery.png": lambda: _recovery(results.recovery),
        "convergence.png": lambda: _convergence(results.convergence),
        "drift.png": lambda: _drift(results.drift),
        "isolation.png": lambda: _isolation(results.isolation),
        "carrying.png": lambda: _carrying(results.carrying),
        "lopsided.png": lambda: _lopsided(results.lopsided),
        "sandbagging.png": lambda: _sandbagging(results.sandbagging),
    }
    for name, draw in figures.items():
        figure = draw()
        with (folder / name).open("xb") as file:
            figure.savefig(file, dpi=120, format="png")
    return list(figures)
