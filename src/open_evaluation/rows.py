# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rows of METHOD.md section 6, and the comparison of a candidate with the locked release.

A value is one number for each match, so every mean has the intervals of section 7.
"""

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from datetime import date

from open_engine import Match, calibrate_win_probability

from .baselines import (
    CALIBRATION_GRID,
    COIN_FLIP,
    DEFAULT_ELO,
    ELO_GRID,
    MIN_TUNING_MATCHES,
    EloSettings,
    FittedBaseline,
    Settings,
    fit,
    higher_rated,
    probabilities,
    team_a_won,
)
from .cycle_data import CycleData
from .eligibility import SIDE_OUT_DOUBLES, Group
from .engine_run import Prediction
from .glicko2 import DEFAULT_GLICKO2, GLICKO2_GRID, Glicko2Settings
from .intervals import (
    RESAMPLES,
    Interval,
    IntervalError,
    PlayedMatch,
    can_be_shown,
    date_interval,
    two_way_interval,
)
from .metrics import (
    Metric,
    absolute_error,
    accuracy,
    brier,
    favourite_bias,
    log_loss,
    squared_error,
)
from .published_sets import publishes, recorded_sets
from .trueskill import DEFAULT_TRUESKILL, TRUESKILL_GRID, TrueSkillSettings
from .withheld import (
    CANDIDATE,
    DEFAULTS,
    WHY_COUNTS_ONLY,
    counts_only,
    favourites_hidden,
    shown_systems,
    why_counts_only,
)

WIN_METRICS: Mapping[str, Metric] = {"brier": brier, "log_loss": log_loss, "accuracy": accuracy}
SHARE_METRICS: Mapping[str, Metric] = {
    "share_mse": squared_error,
    "share_mae": absolute_error,
    "favourite_bias": favourite_bias,
}
_SYSTEMS: Mapping[str, tuple[Sequence[Settings], Settings]] = {
    "Elo": (ELO_GRID, DEFAULT_ELO),
    "Glicko-2": (GLICKO2_GRID, DEFAULT_GLICKO2),
    "TrueSkill": (TRUESKILL_GRID, DEFAULT_TRUESKILL),
}

LOCKED = "Locked release"
FAVOURITES_WITHHELD = (
    "Its accuracy and its favourite-side bias are withheld, because beside those of the locked "
    "release they would tell how a few matches ended."
)
# When the candidate has these numbers too, they can be the ones that would tell it.
_BESIDE_BOTH = (
    "Its accuracy and its favourite-side bias are withheld, because beside those of the locked "
    "release and of the candidate they would tell how a few matches ended."
)
# The numbers in which a match counts for or against the favourite of the row.
_BY_FAVOURITE = ("accuracy", "favourite_bias")

type Values = dict[str, list[float]]  # by metric, one value for each match


@dataclass(frozen=True)
class Estimate:
    """A mean over matches. An interval that is not there is None.

    So both are None on fewer than 30 dates, where their ends could give away the results of single
    matches (intervals.LEAST_SHOWN_DATES). Only a private estimate has them from 4 dates on.

    withheld says that there is no value, because its rating system gets counts only, or because
    this number would give the results of a few matches (withheld.favourites_hidden and, for the
    experience groups and the other groups of matches, withheld.hides_favourites).
    """

    matches: int
    value: float | None
    two_way: Interval | None
    by_date: Interval | None
    withheld: bool = False

    def __post_init__(self) -> None:
        if self.withheld and (self.value, self.two_way, self.by_date) != (None, None, None):
            raise ValueError("a withheld estimate holds no number")


@dataclass(frozen=True)
class Row:
    """One row of the table. Its differences are this row minus the locked release.

    A positive difference in Brier score or log loss means that the locked release
    did better. In accuracy it means the opposite.
    """

    name: str
    settings: str
    note: str
    metrics: Mapping[str, Estimate]
    differences: Mapping[str, Estimate]


@dataclass(frozen=True)
class TunedBaseline:
    """A system as its tuned rows use it, with every match of the ledger in the group's formats."""

    fitted: FittedBaseline[Settings]
    uncalibrated: Mapping[str, float]
    calibrated: Mapping[str, float]


@dataclass(frozen=True)
class Table:
    """The rows in the method's order, all on the matches in common.

    A row that gets counts only takes no match out of them, and has withheld estimates.
    """

    common: tuple[Match, ...]
    rows: tuple[Row, ...]
    tuned: Mapping[str, TunedBaseline]


@dataclass(frozen=True)
class Comparison:
    """The candidate against the locked release, on the scored matches both predicted.

    The differences are locked minus candidate, so a positive one favours the
    candidate. candidate_declined counts scored matches, and locked_declined the
    eligible matches of the window that only the candidate predicted.

    withheld says that the report gives counts only. compare_candidate still gives the
    numbers then, because the criteria need them, and shown() takes them out. favourites_withheld
    says the same of the accuracy and the favourite-side bias of the candidate alone, which no
    criterion reads.

    deciding has the two-way intervals of the differences as the criteria need them, also on dates
    that are too few to show one. No public file may have them, so shown() takes them out too.
    ends_hidden says that there is such an interval and that differences does not show it.
    """

    common: tuple[Match, ...]
    locked: Mapping[str, Estimate]
    candidate: Mapping[str, Estimate]
    differences: Mapping[str, Estimate]
    candidate_declined: int
    locked_declined: int
    withheld: bool = False
    favourites_withheld: bool = False
    deciding: Mapping[str, Interval | None] = field(default_factory=dict)
    ends_hidden: bool = False

    def shown(self) -> "Comparison":
        """The comparison as a report can have it."""
        if not self.withheld:
            side = self.candidate
            if self.favourites_withheld:
                side = _without_favourites(side)
            return replace(self, candidate=side, deciding={})
        locked, candidate, differences = (
            {name: withheld_estimate(one.matches) for name, one in side.items()}
            for side in (self.locked, self.candidate, self.differences)
        )
        return replace(
            self, locked=locked, candidate=candidate, differences=differences, deciding={}
        )


@dataclass(frozen=True)
class _Played:
    """A match as the intervals read it."""

    match_id: str
    played_on: date
    players: tuple[str, ...]


def estimate(
    matches: Sequence[Match],
    values: Sequence[float],
    resamples: int = RESAMPLES,
    *,
    private: bool = False,
) -> Estimate:
    """The mean of one value for each match, with both intervals of section 7.

    On fewer than 30 dates it has them only when it is private. Nothing of a private one may reach
    a public file.
    """
    _check_values(matches, values)
    if not matches:
        return Estimate(0, None, None, None)
    publishes(matches)
    played = _played(matches)
    two_way = by_date = None
    if private or can_be_shown(played):
        two_way = _or_none(two_way_interval, played, values, resamples)
        by_date = _or_none(date_interval, played, values, resamples)
    return Estimate(len(matches), math.fsum(values) / len(values), two_way, by_date)


def by_date(
    matches: Sequence[Match],
    values: Sequence[float],
    resamples: int = RESAMPLES,
    *,
    private: bool = False,
) -> Interval | None:
    """The date interval alone, for a bin of a reliability table. private is as in estimate."""
    _check_values(matches, values)
    publishes(matches)
    played = _played(matches)
    if not (private or can_be_shown(played)):
        return None
    return _or_none(date_interval, played, values, resamples)


def _check_values(matches: Sequence[Match], values: Sequence[float]) -> None:
    """The interval functions refuse this too, but on few dates they are not called."""
    if len(values) != len(matches):
        raise ValueError(f"there are {len(values)} values for {len(matches)} matches")


def _played(matches: Sequence[Match]) -> list[_Played]:
    return [_Played(one.match_id, one.played_on, one.team_a + one.team_b) for one in matches]


def _or_none(
    interval: Callable[[Sequence[PlayedMatch], Sequence[float], int], Interval],
    matches: Sequence[PlayedMatch],
    values: Sequence[float],
    resamples: int,
) -> Interval | None:
    try:
        return interval(matches, values, resamples)
    except IntervalError:
        return None


def withheld_estimate(matches: int) -> Estimate:
    """The count alone, for a system that gets counts only. No matches have no number to hide."""
    return Estimate(matches, None, None, None, withheld=matches > 0)


def no_favourites(row: Row, note: str = FAVOURITES_WITHHELD) -> Row:
    """The row without the numbers in which a match counts for or against its favourite."""
    return replace(
        row,
        note=note,
        metrics=_without_favourites(row.metrics),
        differences=_without_favourites(row.differences),
    )


def _without_favourites(estimates: Mapping[str, Estimate]) -> dict[str, Estimate]:
    return {
        name: withheld_estimate(one.matches) if name in _BY_FAVOURITE else one
        for name, one in estimates.items()
    }


@dataclass(frozen=True)
class Predicted:
    """The scored matches of one group, and the predictions that the rows of a table need.

    history_eligible counts the matches of the group that the baselines can be tuned on. withheld
    says that the engine's defaults get counts only, and why has the words for the note of their
    row, when the counts do not say it.
    """

    group: Group
    scored: tuple[Match, ...]
    locked: Mapping[str, Prediction]
    default: Mapping[str, Prediction]
    history_eligible: int
    withheld: bool
    why: str = ""


def build_table(data: CycleData, resamples: int = RESAMPLES) -> Table:
    """Every row of section 6, on side-out doubles."""
    reason = why_counts_only(data).get(DEFAULTS)
    found = Predicted(
        group=SIDE_OUT_DOUBLES,
        scored=data.scored,
        locked=data.locked,
        default=data.default,
        history_eligible=data.history_eligible,
        withheld=reason is not None,
        why="" if reason is None else WHY_COUNTS_ONLY.get(reason, ""),
    )
    table = build_rows(data, found, resamples)
    hidden = favourites_hidden(data)
    if DEFAULTS not in hidden:
        return table
    beside_both = CANDIDATE in shown_systems(data) and CANDIDATE not in hidden
    note = _BESIDE_BOTH if beside_both else FAVOURITES_WITHHELD
    rows = (no_favourites(row, note) if row.name == DEFAULTS else row for row in table.rows)
    return replace(table, rows=tuple(rows))


def build_rows(data: CycleData, found: Predicted, resamples: int = RESAMPLES) -> Table:
    """The rows of a group. The baselines are tuned on its matches through the lock date."""
    history = [match for match in data.ledger if match.played_on <= data.lock_date]
    formats = found.group.formats
    tuned: dict[str, TunedBaseline] = {}
    defaults: dict[str, Mapping[str, float]] = {}
    for name, (grid, default) in _SYSTEMS.items():
        fitted = fit(history, data.cfg, grid, default, found.group)
        defaults[name] = probabilities(data.ledger, default, formats)
        raw = (
            defaults[name]
            if fitted.settings == default
            else probabilities(data.ledger, fitted.settings, formats)
        )
        calibrated = {key: calibrate_win_probability(p, fitted.a) for key, p in raw.items()}
        tuned[name] = TunedBaseline(fitted, raw, calibrated)

    baselines = [*defaults.values(), *(one.uncalibrated for one in tuned.values())]
    if any(match.match_id not in one for match in found.scored for one in baselines):
        raise ValueError("a baseline declined a scored match, and its rows would have to go")
    # Only the engine's defaults can decline a match. With counts only they take none out.
    by_default = tuple(match for match in found.scored if match.match_id in found.default)
    publishes(by_default)
    common = found.scored if found.withheld else by_default
    locked = engine_values(common, found.locked)

    def row(name: str, values: Values, settings: str = "", note: str = "") -> Row:
        return Row(
            name=name,
            settings=settings,
            note=note,
            metrics=_estimates(common, values, resamples),
            differences=_estimates(
                common,
                minus({key: values[key] for key in WIN_METRICS if key in values}, locked),
                resamples,
            ),
        )

    rows = [
        Row(
            LOCKED,
            data.cfg.params_version or "",
            "",
            _estimates(common, locked, resamples),
            {},
        ),
        _counts_row(found, len(by_default), locked)
        if found.withheld
        else row(DEFAULTS, engine_values(common, found.default), "Config()"),
    ]
    for name, (_, default) in _SYSTEMS.items():
        one = tuned[name]
        settings = _describe(one.fitted.settings)
        untuned = "" if one.fitted.tuned else _untuned_note(found.history_eligible)
        rows += [
            row(
                f"{name}, tuned and calibrated",
                win_values(common, one.calibrated),
                f"{settings}, a {one.fitted.a:.2f}",
                untuned or _bound_note(one.fitted.a),
            ),
            row(
                f"{name}, tuned, uncalibrated",
                win_values(common, one.uncalibrated),
                settings,
                untuned,
            ),
            row(f"{name}, default", win_values(common, defaults[name]), _describe(default)),
        ]
    calls = {
        match.match_id: higher_rated(found.locked[match.match_id].expected) for match in common
    }
    hard = win_values(common, calls)
    del hard["log_loss"]  # not defined for a call of 1 or 0
    rows += [
        row("Higher-rated team wins", hard),
        row("Coin flip", win_values(common, {match.match_id: COIN_FLIP for match in common})),
    ]
    return Table(common, tuple(rows), tuned)


def _counts_row(found: Predicted, predicted: int, metrics: Collection[str]) -> Row:
    """The row of the engine's defaults when it gets counts only."""
    declined = len(found.scored) - predicted
    why = f", because {found.why}" if found.why else ""
    return Row(
        name=DEFAULTS,
        settings="Config()",
        note=f"Counts only: {predicted} scored matches predicted and {declined} declined{why}.",
        metrics={name: withheld_estimate(predicted) for name in metrics},
        differences={name: withheld_estimate(predicted) for name in WIN_METRICS},
    )


def compare_candidate(data: CycleData, resamples: int = RESAMPLES) -> Comparison:
    """The paired comparison that the criteria of section 9 read. A report shows its shown()."""
    if data.candidate is None:
        raise ValueError("the cycle has no candidate")
    common = tuple(match for match in data.scored if match.match_id in data.candidate)
    # The counts of declined matches are of all that the candidate predicts.
    publishes(match for match in data.window if match.match_id in data.candidate)
    withheld = CANDIDATE in counts_only(data)
    locked = engine_values(common, data.locked)
    candidate = engine_values(common, data.candidate)
    decisive = minus({key: locked[key] for key in ("brier", "log_loss")}, candidate)
    # Numbers that no report shows name no set that is published.
    with recorded_sets() if withheld else nullcontext():
        sides = [_estimates(common, values, resamples) for values in (locked, candidate)]
        private = {
            name: estimate(common, one, resamples, private=True) for name, one in decisive.items()
        }
    deciding = {name: one.two_way for name, one in private.items()}
    differences = private
    if hidden := not can_be_shown(_played(common)):
        differences = {
            name: replace(one, two_way=None, by_date=None) for name, one in private.items()
        }
    return Comparison(
        common=common,
        locked=sides[0],
        candidate=sides[1],
        differences=differences,
        deciding=deciding,
        ends_hidden=hidden and any(one is not None for one in deciding.values()),
        withheld=withheld,
        favourites_withheld=CANDIDATE in favourites_hidden(data),
        candidate_declined=len(data.scored) - len(common),
        locked_declined=sum(
            match.match_id in data.candidate and match.match_id not in data.locked
            for match in data.eligible_window
        ),
    )


def point_share(match: Match) -> float:
    """Team A's share of all the points of the match."""
    points_a = sum(a for a, _ in match.games)
    return points_a / sum(a + b for a, b in match.games)


def _values(
    metrics: Mapping[str, Metric], predicted: Sequence[float], observed: Sequence[float]
) -> Values:
    return {
        name: [metric(p, o) for p, o in zip(predicted, observed, strict=True)]
        for name, metric in metrics.items()
    }


def win_values(matches: Sequence[Match], chances: Mapping[str, float]) -> Values:
    """The values of a row that only predicts who wins."""
    won = [float(team_a_won(match)) for match in matches]
    return _values(WIN_METRICS, [chances[match.match_id] for match in matches], won)


def engine_values(matches: Sequence[Match], predictions: Mapping[str, Prediction]) -> Values:
    """The values of an engine, which alone also predicts a share of the points."""
    found = [predictions[match.match_id] for match in matches]
    chances = {one.match_id: one.win_probability for one in found}
    shares = [point_share(match) for match in matches]
    return win_values(matches, chances) | _values(
        SHARE_METRICS, [one.expected for one in found], shares
    )


def minus(values: Values, other: Values) -> Values:
    """The paired differences of every metric in values."""
    return {
        name: [a - b for a, b in zip(ours, other[name], strict=True)]
        for name, ours in values.items()
    }


def _estimates(matches: Sequence[Match], values: Values, resamples: int) -> dict[str, Estimate]:
    return {name: estimate(matches, one, resamples) for name, one in values.items()}


def _describe(settings: Settings) -> str:
    match settings:
        case EloSettings(k):
            return f"K {k:g}"
        case Glicko2Settings(tau, initial_rd, period_days):
            return f"tau {tau:g}, RD {initial_rd:g}, {period_days}-day period"
        case TrueSkillSettings(beta, tau):
            return f"beta {beta:.4g}, tau {tau:.4g}"
    raise TypeError(f"no text for {type(settings).__name__}")


def _untuned_note(eligible: int) -> str:
    return (
        f"The history holds {eligible} of the {MIN_TUNING_MATCHES} eligible matches that tuning "
        "needs, so the defaults are used."
    )


def _bound_note(a: float) -> str:
    if a in (CALIBRATION_GRID[0], CALIBRATION_GRID[-1]):
        return f"The fitted a is at its bound, {a:.2f}."
    return ""
