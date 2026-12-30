# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lopsided teams, and the fit of the weight again: METHOD.md section 11, for team-weight.

The lopsided team of a match is the one whose partners are further apart in rating. Its residual
is its actual share of the points minus the expected one.

The rows here are of one quantity: the share of the points that team A won. A reader is taken to
know every expected share, so a mean residual or bias gives a sum of actual shares, with the
factor 1 where team A is the team that it looks at and -1 where team B is. This also covers the
expected shares. Each published one stands in a number beside the actual share of its match and
with the same factor, so a sum that leaves the expected shares of a few leaves their actual ones
too. The point-share bins give the expected share alone, with the factors of the actual one.

_share_rows has every published sum of actual shares. These numbers are made from them too, and
are no such sum:
- the mean absolute error: its factor is 1 when team A did better than expected and -1 when it did
  worse, so only who knows the result knows the factor
- the mean squared error: it has the square of each share too. The difference of two sides on the
  same matches loses that, and then each match has another factor, twice the difference of its
  two expected shares. While that differs from match to match, rows of 1 and -1 do not cancel it
  in some matches and leave a few. This is no guard: when the two predictions differ by one same
  amount toward the lopsided team, or away from it, in every match of a shown bin, and in no other
  match but a few, the bin cancels and the sum gives those few
- the fit: it is a quotient of sums in which each match has another factor as well
- the main share and the check of the comparison with the players' own estimates (gap_comparison):
  the main one is a quotient of two fits, and the check a quotient of products of fitted
  strengths. Both need the private estimates and are shown as whole percentages. METHOD.md section
  11 accepts what is left
Who won, and every number that is made from it, is another quantity (segment_groups).

As in every part of a report, there is no interval on fewer than 30 dates, also not for the repeated
fit (intervals.LEAST_SHOWN_DATES). On 30 dates or more an end can still rest on fewer than 20
matches, and the search does not cover that.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from open_engine import Match, ScoringType

from . import OpenEvalError
from .cycle_data import MIN_MATCHES, CycleData
from .cycle_plan import FittedValue, InRepositoryCandidate
from .engine_run import Prediction
from .few_sums import Factors, gives_a_few
from .intervals import LEAST_SHOWN_DATES, RESAMPLES, SINGLE_DATES, Interval
from .metrics import bin_index
from .published_sets import publishes
from .report_numbers import FEW_DATES, NO_MATCHES, by_date, count, two_way
from .report_section import Section, SectionError
from .report_text import bullets, code, heading, paragraph, table
from .rows import Estimate, estimate, point_share
from .segment_groups import FEW, WITHHELD, ones, player_ratings_before
from .weight_fit import MIN_MATCHES as FEWEST_TO_FIT
from .weight_fit import WARNINGS, Reason, WeightFit, fit_weight, shown
from .withheld import (
    CANDIDATE,
    DEFAULTS,
    counts_only,
    favourites_hidden,
    shown_kinds,
    shown_systems,
)

LOPSIDED_FILE = "lopsided-teams.csv"
LOPSIDED_COLUMNS = (
    *("kind", "from", "to", "side", "measure", "matches", "value"),
    *("two_way_low", "two_way_high", "by_date_low", "by_date_high", "hidden"),
)
# The bins are on this side-out scale, whatever the release has.
SCALE = 2.9
EDGES = (0.5, 1.0)
BINS = ("Below 0.5", "0.5 to below 1.0", "1.0 and above")
COUNTS_ONLY = "counts only"
FIT_ERROR = "could not be repeated"
IN_WINDOW = "cutoff in the window"
# The fit is there, and only the ends of its intervals are not.
NO_ENDS = f"fewer than {LEAST_SHOWN_DATES} dates"

_TITLE = "Lopsided teams"
# The same change to both partners can move the difference of their ratings in its last digit.
_EQUAL = 1e-9
_SAYS = {FEW: "too few", WITHHELD: "withheld", COUNTS_ONLY: "count only"}
_NOT_PUBLISHED = "not published"
_NO_FIT: Mapping[Reason, tuple[str, str]] = {
    "too_few_matches": (
        f"fewer than {FEWEST_TO_FIT} matches",
        f"There is no repeated fit, because it has fewer than {FEWEST_TO_FIT} matches.",
    ),
    "flat": ("no weight", "There is no repeated fit, because the losses point to no weight."),
    "grid_end": (
        "end of the grid",
        "There is no repeated fit, because the best weight is at an end of the grid.",
    ),
    "one_date": (
        "too few dates",
        f"There is no repeated fit, because its matches are on {SINGLE_DATES} dates or fewer.",
    ),
}

type _Side = Literal["locked", "candidate"]


@dataclass(frozen=True)
class LopsidedBin:
    """The matches of a bin. lopsided is 1 for each in which it is team A, and -1 for team B."""

    matches: tuple[Match, ...]
    lopsided: Factors
    hidden: str | None


@dataclass(frozen=True)
class Lopsided:
    """The bins in the order of BINS, and how many matches have two equal gaps."""

    bins: tuple[LopsidedBin, ...]
    equal: int


@dataclass(frozen=True)
class _Fit:
    """The plan's value beside the repeated fit. hidden says why there is none."""

    planned: FittedValue
    found: WeightFit | None
    hidden: str | None
    says: str | None


def build_lopsided_teams(data: CycleData) -> Section:
    """The residuals of the lopsided teams, and the fit of the plan's value again."""
    candidate, planned = data.plan.candidate, data.plan.fitted_value
    if not isinstance(candidate, InRepositoryCandidate) or data.candidate is None:
        raise SectionError("the part on lopsided teams needs the candidate that it is about")
    if planned is None:
        raise SectionError("the part on lopsided teams needs the fitted value of the plan")
    found = lopsided_of(data)
    sides: dict[_Side, Mapping[str, Prediction]] = {
        "locked": data.locked,
        "candidate": data.candidate,
    }
    numbers = [
        None
        if one.hidden or not one.matches
        else {side: _residual(one, predicted) for side, predicted in sides.items()}
        for one in found.bins
    ]
    fit = _repeat(data, planned)
    blocks = [*_bins_text(data, found, numbers), *_fit_text(fit)]
    return Section(_TITLE, "\n\n".join(blocks), {LOPSIDED_FILE: _file(found, numbers, fit)}, {})


# The bins.


def lopsided_of(data: CycleData) -> Lopsided:
    """The scored matches that both sides predicted, by how much larger the larger gap is.

    The bins are the last numbers of a report to be shown, so nothing else gives way to them. The
    largest comes first. Who won a match changes nothing here.
    """
    ratings = player_ratings_before(data)
    unit = SCALE / data.cfg.scale_by_scoring[ScoringType.SIDE_OUT]
    members: list[dict[str, int]] = [{} for _ in BINS]
    matches: list[list[Match]] = [[] for _ in BINS]
    equal = 0
    for match in data.scored:
        if match.match_id not in (data.candidate or {}):
            continue
        a1, a2, b1, b2 = ratings[match.match_id]
        more = abs(a1 - a2) - abs(b1 - b2)
        if abs(more) <= _EQUAL:
            equal += 1
            continue
        place = sum(edge <= abs(more) * unit for edge in EDGES)
        matches[place].append(match)
        members[place][match.match_id] = 1 if more > 0 else -1
    given = _share_rows(data)
    hidden: dict[int, str | None] = {}
    for place in sorted(range(len(BINS)), key=lambda place: -len(matches[place])):
        if not matches[place]:
            hidden[place] = None
        elif CANDIDATE in counts_only(data):
            hidden[place] = COUNTS_ONLY
        elif len(matches[place]) < MIN_MATCHES:
            hidden[place] = FEW
        else:
            hidden[place] = WITHHELD if gives_a_few(members[place], given) else None
            if hidden[place] is None:
                given.append(members[place])
    return Lopsided(
        tuple(
            LopsidedBin(tuple(own), signs, hidden[place])
            for place, (own, signs) in enumerate(zip(matches, members, strict=True))
        ),
        equal,
    )


def _share_rows(data: CycleData) -> list[Factors]:
    """The factors of team A's shares of the points in each sum that the report already has."""
    scored, systems, hidden = data.scored, shown_systems(data), favourites_hidden(data)
    common = [one for one in scored if one.match_id in systems.get(DEFAULTS, {one.match_id})]
    # The bias against the exact share of a game is on all scored matches.
    biases = [(common, data.locked), (scored, data.locked)]
    if DEFAULTS in systems and DEFAULTS not in hidden:
        biases.append((common, data.default))
    if CANDIDATE in systems and data.candidate is not None:
        compared = [one for one in scored if one.match_id in systems[CANDIDATE]]
        biases.append((compared, data.locked))
        if CANDIDATE not in hidden:
            biases.append((compared, data.candidate))
    biases += [
        ([one for one in scored if one.match_type is kind], data.locked)
        for kind in shown_kinds(scored)
    ]
    # The bins of the point-share table are there at any size.
    bins: defaultdict[int, list[Match]] = defaultdict(list)
    for match in scored:
        bins[bin_index(data.locked[match.match_id].expected)].append(match)
    return [
        *(_favourites(own, side) for own, side in biases),
        *(ones(own) for _, own in sorted(bins.items())),
    ]


def _favourites(matches: Iterable[Match], predictions: Mapping[str, Prediction]) -> Factors:
    """The factors of a favourite-side bias. As in metrics, team A is it at an even share."""
    return {
        match.match_id: 1 if predictions[match.match_id].expected >= 0.5 else -1
        for match in matches
    }


def _residual(one: LopsidedBin, predictions: Mapping[str, Prediction]) -> Estimate:
    values = [
        one.lopsided[match.match_id] * (point_share(match) - predictions[match.match_id].expected)
        for match in one.matches
    ]
    return estimate(one.matches, values, RESAMPLES)


type _Numbers = Sequence[Mapping[_Side, Estimate] | None]


def _bins_text(data: CycleData, found: Lopsided, numbers: _Numbers) -> Iterator[str]:
    if (other := data.runs_instead) is not None:
        yield paragraph(
            "This run scored another release than the one in the lock: engine "
            f"{other.engine_version} with the settings {code(other.parameter_set)}. The locked "
            "release in this part is that release."
        )
    yield paragraph(
        "This part shows how lopsided teams did against both predictions. The lopsided team of a "
        "match is the one whose partners are further apart in rating. It is for information and "
        "decides nothing."
    )
    yield table(
        (
            *("Its gap is larger by", "Matches", "Locked release, two-way interval"),
            *("Date interval", "Candidate, two-way interval", "Date interval"),
        ),
        [
            (name, str(len(one.matches)), *_cells(one, own))
            for name, one, own in zip(BINS, found.bins, numbers, strict=True)
        ],
    )
    equal = count(found.equal, "match has", "matches have")
    yield paragraph(
        "The table is on the scored matches that both sides predicted. "
        f"Beside it, {equal} two equal gaps and no lopsided team."
    )
    if reasons := [*_reasons(data, found)]:
        yield paragraph("Where the table has a count and no result, it says why:")
        yield bullets(reasons)
    yield paragraph(
        "Each number is the share of the points that the lopsided team won, minus the share that "
        "was predicted for it. Above zero it did better than predicted, and below zero worse. The "
        "gaps and the bins of both sides are made from the ratings of the locked release just "
        "before the match. The candidate predicts from ratings of its own. The bins "
        f"are on a side-out rating scale of {SCALE}. The date intervals are too narrow, because "
        f"players recur across dates. {FEW_DATES}"
    )
    yield paragraph(
        "Numbers of the locked release that are below zero and fall from row to row are what a "
        "weaker partner who counts for more than half would look like. Other causes can look the "
        "same. This says how to read the table, and not what it shows."
    )


def _cells(one: LopsidedBin, own: Mapping[_Side, Estimate] | None) -> tuple[str, ...]:
    if own is None:
        return (_SAYS[one.hidden] if one.hidden else NO_MATCHES,) * 4
    return tuple(
        text
        for side in own.values()
        for text in (two_way(side, signed=True), by_date(side, signed=True))
    )


def _reasons(data: CycleData, found: Lopsided) -> Iterator[str]:
    used = {one.hidden for one in found.bins}
    if COUNTS_ONLY in used:
        yield (
            f"Count only: both sides predicted fewer than {MIN_MATCHES} scored matches."
            if data.untested
            else "Count only: the candidate gets counts only in this report, because its results "
            f"would give those of fewer than {MIN_MATCHES} matches."
        )
    if FEW in used:
        yield (
            f"Too few: there are fewer than {MIN_MATCHES} matches, and the result of so few can "
            "point to one of them."
        )
    if WITHHELD in used:
        yield (
            "Withheld: together with other numbers of this report, the result would give those of "
            f"fewer than {MIN_MATCHES} matches."
        )


# The fit.


def _repeat(data: CycleData, planned: FittedValue) -> _Fit:
    """The rule of the plan on the matches of this export, up to the plan's cutoff."""
    if planned.cutoff >= data.window_start:
        return _Fit(
            planned,
            None,
            IN_WINDOW,
            "There is no repeated fit, because the plan's cutoff is not before the window of this "
            "cycle.",
        )
    ledger = [match for match in data.ledger if match.played_on <= planned.cutoff]
    try:
        found = fit_weight(ledger, data.cfg)
    except (OpenEvalError, ArithmeticError, ValueError):
        # The fit decides nothing, so the report goes on. An error can name a match, so its
        # words stay out.
        return _Fit(planned, None, FIT_ERROR, "The fit could not be repeated, by an error.")
    if found.reason in _NO_FIT:
        return _Fit(planned, found, *_NO_FIT[found.reason])
    # The ratings of a fit are made from every match, also from those that it does not score.
    publishes(ledger)
    return _Fit(planned, found, None, None)


def _fit_text(fit: _Fit) -> Iterator[str]:
    planned = fit.planned
    yield heading(3, "The fitted weight")
    yield paragraph(
        f"The plan's {code('w')} is the weight of the weaker partner. It was fitted before the "
        "lock, and the candidate in this report has this value. The second row repeats the fit "
        "by the same rule, on the matches of this report's export up to the plan's cutoff."
    )
    yield table(
        (
            *("Fit", code("w"), "Cutoff", "Data version", "Matches"),
            *("Two-way interval", "Date interval"),
        ),
        [
            (
                *("In the plan", shown(planned.value), str(planned.cutoff)),
                *(code(planned.data_version), *[_NOT_PUBLISHED] * 3),
            ),
            ("Repeated", _value(fit), str(planned.cutoff), "of this report", *_fit_cells(fit)),
        ],
    )
    if fit.hidden is not None:
        yield paragraph(fit.says)
    else:
        yield paragraph(
            "The two can differ, because matches can be added, corrected or voided after the "
            "plan's fit. They can also differ when the value was fitted with another release than "
            f"the one of this report. {code('plan.md')} names the release of the fit."
        )
        if _without_ends(fit):
            yield paragraph(
                f"The matches of the repeated fit are on {NO_ENDS}, so the ends of its intervals "
                "are withheld: they could give away the results of single matches. Neither of "
                "them would be a criterion, and this fit decides nothing about whether the "
                "candidate ships."
            )
        else:
            yield paragraph(
                "Neither interval is a criterion, and this fit decides nothing about whether the "
                "candidate ships. The date interval is too narrow, because players recur across "
                "dates."
            )
    yield paragraph(*WARNINGS)


def _value(fit: _Fit) -> str:
    if fit.hidden == FIT_ERROR:
        return FIT_ERROR
    return "none" if fit.hidden or fit.found is None else shown(fit.found.fit)


def _fit_cells(fit: _Fit) -> tuple[str, str, str]:
    if fit.found is None:
        return ("none", "none", "none")
    return (str(fit.found.matches), _interval(_two_way(fit)), _interval(_dates(fit)))


def _without_ends(fit: _Fit) -> bool:
    """Whether there is a fit on too few dates to show its intervals."""
    return not fit.hidden and fit.found is not None and fit.found.dates < LEAST_SHOWN_DATES


def _two_way(fit: _Fit) -> Interval | None:
    if fit.hidden or fit.found is None or _without_ends(fit):
        return None
    return fit.found.two_way


def _dates(fit: _Fit) -> Interval | None:
    if fit.hidden or fit.found is None or _without_ends(fit):
        return None
    return fit.found.by_date


def _interval(found: Interval | None) -> str:
    return "none" if found is None else f"[{shown(found.low)}, {shown(found.high)}]"


# The table of numbers.


def _file(found: Lopsided, numbers: _Numbers, fit: _Fit) -> str:
    """Every number of the part with every digit, and the count of what is left out."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(LOPSIDED_COLUMNS)
    for cells in (*_bin_lines(found, numbers), *_fit_lines(fit)):
        # repr of a float reads back as the same number.
        writer.writerow([repr(cell) if isinstance(cell, float) else cell for cell in cells])
    return out.getvalue()


type _Cells = tuple[str | int | float | None, ...]


def _bin_lines(found: Lopsided, numbers: _Numbers) -> Iterator[_Cells]:
    starts, ends = (0.0, *EDGES), (*EDGES, None)
    for start, end, one, own in zip(starts, ends, found.bins, numbers, strict=True):
        for side in ("locked", "candidate"):
            each = None if own is None else own[side]
            yield (
                *("bin", start, end, side, "residual", len(one.matches)),
                *(None if each is None else each.value,),
                *_ends(None if each is None else each.two_way),
                *_ends(None if each is None else each.by_date),
                one.hidden,
            )
    yield ("equal_gaps", None, None, None, None, found.equal, *[None] * 6)


def _fit_lines(fit: _Fit) -> Iterator[_Cells]:
    yield ("fit", None, None, "plan", "w", None, fit.planned.value, *[None] * 5)
    found = fit.found
    yield (
        *("fit", None, None, "repeated", "w", None if found is None else found.matches),
        None if fit.hidden or found is None else found.fit,
        *(*_ends(_two_way(fit)), *_ends(_dates(fit))),
        NO_ENDS if _without_ends(fit) else fit.hidden,
    )


def _ends(found: Interval | None) -> tuple[float | None, float | None]:
    return (None, None) if found is None else (found.low, found.high)
