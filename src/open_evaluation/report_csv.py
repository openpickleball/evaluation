# SPDX-License-Identifier: AGPL-3.0-or-later
"""The CSV files of a cycle's report: every table of it, with every digit."""

import csv
import io
from collections.abc import Iterable, Iterator

from .cycle_result import CycleResult
from .group_results import counts_by_group
from .information import CANDIDATE, LOCKED, BinTable
from .intervals import Interval
from .quartiles import MIN_MEMBERS, Quartiles
from .rows import Estimate

CSV_FILES = (
    "rows.csv",
    "differences.csv",
    "reliability.csv",
    "point-share.csv",
    "information.csv",
    "chains.csv",
    "groups.csv",
)
FEW = f"fewer than {MIN_MEMBERS}"
WITHHELD = "withheld"

_INTERVALS = ("two_way_low", "two_way_high", "by_date_low", "by_date_high")
_ROWS = ("set", "row", "settings", "note", "metric", "matches", "value", *_INTERVALS)
_DIFFERENCES = ("row", "difference", "metric", "matches", "value", *_INTERVALS)
_BINS = ("row", "from", "to", "matches", "predicted", "observed", "by_date_low", "by_date_high")
_INFORMATION = (
    *("table", "group", "side", "measure", "count", "value", *_INTERVALS),
    *("q1", "median", "q3", "hidden"),
)
_GROUPS = ("group", "row", "settings", "note", "kind", "measure", "matches", "value")
_CHAINS = ("kind", "state", "submitted_via", "has_event", "chains")

type Cells = tuple[str | int | float | None, ...]


def csv_files(result: CycleResult) -> dict[str, str]:
    """Every CSV file by name. A cell with no value is empty.

    Every row names the run, so that a file that is passed on alone still says when it
    is not from the locked one.
    """
    run = result.run_name
    tables = result.information.reliability
    texts = (
        _csv(run, _ROWS, _rows(result)),
        _csv(run, _DIFFERENCES, _differences(result)),
        _csv(run, _BINS, _bins(one for one in tables if one.predicts == "win_probability")),
        _csv(run, _BINS, _bins(one for one in tables if one.predicts == "point_share")),
        _csv(run, _INFORMATION, _information(result)),
        _csv(run, _CHAINS, _chains(result)),
        _csv(run, (*_GROUPS, *_INTERVALS, "hidden"), _groups(result)),
    )
    return dict(zip(CSV_FILES, texts, strict=True))


def _csv(run: str, header: tuple[str, ...], rows: Iterable[Cells]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("run", *header))
    for row in rows:
        # repr of a float reads back as the same number.
        cells = [repr(float(cell)) if isinstance(cell, float) else cell for cell in row]
        writer.writerow((run, *cells))
    return out.getvalue()


def _ends(interval: Interval | None) -> Cells:
    return (None, None) if interval is None else (interval.low, interval.high)


def _estimate(one: Estimate) -> Cells:
    return (one.matches, one.value, *_ends(one.two_way), *_ends(one.by_date))


def _rows(result: CycleResult) -> Iterator[Cells]:
    for row in result.table.rows:
        for metric, one in row.metrics.items():
            yield ("common", row.name, row.settings, row.note, metric, *_estimate(one))
    comparison = result.comparison
    if comparison is not None:
        for name, metrics in ((LOCKED, comparison.locked), (CANDIDATE, comparison.candidate)):
            for metric, one in metrics.items():
                yield ("both predicted", name, None, None, metric, *_estimate(one))


def _differences(result: CycleResult) -> Iterator[Cells]:
    for row in result.table.rows:
        for metric, one in row.differences.items():
            yield (row.name, "row minus locked release", metric, *_estimate(one))
    if result.comparison is not None:
        for metric, one in result.comparison.differences.items():
            yield (CANDIDATE, "locked release minus candidate", metric, *_estimate(one))


def _bins(tables: Iterable[BinTable]) -> Iterator[Cells]:
    for table in tables:
        for row in table.bins:
            one = row.bin
            upper = (round(one.lower * 10) + 1) / 10
            means = (one.count, one.predicted, one.observed)
            yield (table.side, one.lower, upper, *means, *_ends(row.interval))


def _information(result: CycleResult) -> Iterator[Cells]:
    for measure in result.information.measures:
        one = measure.estimate
        hidden = None
        if one.matches and one.value is None:
            hidden = WITHHELD if measure.withheld else FEW
        name = (measure.table, measure.group, measure.side, measure.measure)
        yield (*name, *_estimate(one), None, None, None, hidden)
    if result.break_totals is not None:
        for total in result.break_totals.groups:
            for name, value in (("share_mae", total.share_mae), ("brier", total.brier)):
                yield ("break_total", total.name, LOCKED, name, total.matches, value, *[None] * 8)
            yield _count("break_total", "waiting", total.waiting, total.name)
    declined = result.information.no_burn_in_declined
    if declined is not None:
        yield _count("no_burn_in", "candidate_declined", declined.candidate)
        yield _count("no_burn_in", "locked_declined", declined.locked)
    yield from _ratings(result)
    yield from _play(result)


def _count(table: str, measure: str, count: int, group: str = "") -> Cells:
    return (table, group, None, measure, count, *[None] * 9)


def _value(
    table: str, measure: str, count: int, value: float | None, *, hidden: str | None = None
) -> Cells:
    """A value with its count. Without one, it is hidden for this reason or as a small group."""
    if hidden is None and count and value is None:
        hidden = FEW
    return (table, "", None, measure, count, value, *[None] * 7, hidden)


def _spread(
    table: str, measure: str, found: Quartiles | None, group: str = "", *, counted: bool = True
) -> Cells:
    """A small group is only said to be small, without its size. counted gives the others'."""
    if found is None:
        return (table, group, None, measure, *[None] * 9, FEW)
    values = (found.q1, found.median, found.q3)
    members = found.members if counted else None
    return (table, group, None, measure, members, *[None] * 5, *values, None)


def _ratings(result: CycleResult) -> Iterator[Cells]:
    settling, stability = result.information.settling, result.information.stability
    if settling is None:
        yield _spread("settling", "distance_from_later_level", None)
    else:
        for one in settling.checkpoints:
            group = f"after match {one.after}"
            yield _spread("settling", "distance_from_later_level", one.distance, group)
        # Its members are the players who settled, and an exact number of them is not public.
        found = settling.matches_to_settle
        yield _spread("settling", "matches_to_settle", found, counted=False)
    yield _spread("stability", "weekly_change", stability.weekly_change)
    yield _spread("stability", "rank_correlation", stability.rank_correlation)


def _play(result: CycleResult) -> Iterator[Cells]:
    window, checks = result.information.window, result.checks
    yield _count("window", "singles", window.singles)
    yield _count("window", "rally", window.rally)
    yield _count("window", "tournaments", window.tournaments)
    yield _count("window", "tournament_matches", window.tournament_matches)
    for kind, count in checks.match_types.items():
        yield _count("match_type_mix", "matches", count, kind)
    team = checks.submitting_team
    hidden = None if team.withheld is None else WITHHELD
    yield _value("submitting_team", "share_won", team.matches, team.share_won, hidden=hidden)
    spread = checks.submitters
    yield _spread("submitters", "matches", None if spread is None else spread.matches)
    yield _spread("submitters", "share_of_matches", None if spread is None else spread.share)
    yield _count("connectivity", "players", checks.connectivity.players)
    yield _count("connectivity", "groups", checks.connectivity.groups)
    yield _count("connectivity", "outside_largest", checks.connectivity.outside_largest)


def _chains(result: CycleResult) -> Iterator[Cells]:
    counts = result.counts
    for state, chains in result.checks.withheld_chains.items():
        yield ("withheld", state, None, None, chains)
    for row in counts.unconfirmed_window_matches:
        event = "true" if row.has_event else "false"
        yield ("unconfirmed", row.state, row.submitted_via, event, row.chains)
    yield ("corrected", None, None, None, counts.corrected_window_chains)
    for one in counts.disputed_window_chains:
        yield ("disputed", one.state, None, None, one.chains)


def _groups(result: CycleResult) -> Iterator[Cells]:
    """The counts of all four groups, and the numbers of each group that has them."""
    for one in counts_by_group(result.data):
        for name in ("in_window", "eligible", "scored", "history_eligible"):
            many = getattr(one, name)
            yield (one.group.name, None, None, None, "count", name, many, *[None] * 6)
    for found in result.groups:
        if found.table is None:
            continue
        for row in found.table.rows:
            about = (found.group.name, row.name, row.settings, row.note)
            for kind, estimates in (
                ("score", row.metrics),
                ("row minus locked release", row.differences),
            ):
                for metric, one in estimates.items():
                    hidden = WITHHELD if one.withheld else None
                    yield (*about, kind, metric, *_estimate(one), hidden)
        many, mean = len(found.table.common), found.favourite_chance
        about = (found.group.name, LOCKED, found.table.rows[0].settings, None)
        yield (*about, "score", "mean_favourite_chance", many, mean, *[None] * 5)
