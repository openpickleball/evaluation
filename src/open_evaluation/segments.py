# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results by match type, club and rating band of a candidate's report: METHOD.md section 10.

segment_groups says which matches are in each segment and what can be shown of it. What is
left out has its count and the reason here, and nothing else.
"""

import csv
import io
import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from open_engine import Match

from .baselines import team_a_won
from .cycle_data import MIN_MATCHES, CycleData
from .engine_run import Prediction
from .intervals import RESAMPLES, Interval
from .metrics import accuracy, brier
from .report_numbers import (
    MATCH_TYPES,
    NO_DATE_INTERVAL,
    NO_MATCHES,
    count,
    interval,
    number,
    two_way,
)
from .report_section import Section
from .report_text import bullets, code, heading, paragraph, table
from .rows import Estimate, by_date, estimate
from .segment_groups import (
    CLUB_MATCHES,
    CLUB_PLAYERS,
    FEW,
    SMALL_POOL,
    WITHHELD,
    Kind,
    Segment,
    SegmentBin,
    Segments,
    segments_of,
)

SEGMENTS_FILE = "segments.csv"
SEGMENTS_COLUMNS = (
    *("kind", "segment", "from", "to", "side", "measure", "matches", "value"),
    *("two_way_low", "two_way_high", "by_date_low", "by_date_high", "hidden"),
)

_TITLE = "Results by match type, club and rating band"
_LOCKED, _CANDIDATE = "locked", "candidate"
_SIDES = {_LOCKED: "Locked release", _CANDIDATE: "Candidate"}
_HEADINGS: Mapping[Kind, tuple[str, str]] = {
    "match_type": ("Match types", "Match type"),
    "club": ("Clubs", "Club"),
    "rating_band": ("Rating bands", "Mean rating"),
}
# What a cell of the report says in place of each reason. The text explains the words.
_SAYS = {FEW: "too few", SMALL_POOL: "count only", WITHHELD: "withheld"}

type _Sides = Mapping[str, Mapping[str, Prediction]]
type _Cells = tuple[str | int | float | None, ...]


@dataclass(frozen=True)
class _Line:
    """The numbers for all matches of a segment, by the name of the side."""

    favourite_won: Estimate
    favourite_chance: Mapping[str, Estimate]
    brier: Mapping[str, Estimate]


@dataclass(frozen=True)
class _BinLine:
    """The numbers of a bin. Everything is seen from team A, as in the other tables of bins."""

    predicted: Mapping[str, float]
    observed: float
    interval: Interval | None


@dataclass(frozen=True)
class _Shown:
    """A segment with its numbers, and None in place of those that are left out."""

    segment: Segment
    line: _Line | None
    bins: tuple[_BinLine | None, ...]


def build_segments(data: CycleData) -> Section:
    """The segment calibration. With counts only for the candidate it has no number of it."""
    found = segments_of(data)
    sides: _Sides = {_LOCKED: data.locked}
    if found.both and data.candidate is not None:
        sides |= {_CANDIDATE: data.candidate}
    shown = [_with_numbers(one, sides) for one in found.segments]
    release = "the locked release" if data.runs_instead is None else "the release that ran"
    blocks = [*_introduction(data, release, found, shown)]
    for kind in _HEADINGS:
        blocks += _kind(
            data, release, kind, [one for one in shown if one.segment.kind == kind], sides
        )
    return Section(_TITLE, "\n\n".join(blocks), {SEGMENTS_FILE: _file(shown, sides)}, {})


# The numbers.


def _with_numbers(segment: Segment, sides: _Sides) -> _Shown:
    line = None
    if segment.matches and segment.hidden is None:
        line = _line(segment.matches, sides)
    bins = tuple(None if one.hidden else _bin_line(one, sides) for one in segment.bins)
    return _Shown(segment, line, bins)


def _chances(matches: Sequence[Match], predictions: Mapping[str, Prediction]) -> list[float]:
    return [predictions[match.match_id].win_probability for match in matches]


def _line(matches: Sequence[Match], sides: _Sides) -> _Line:
    won = [float(team_a_won(match)) for match in matches]
    locked = _chances(matches, sides[_LOCKED])

    def mean(values: Sequence[float]) -> Estimate:
        return estimate(matches, values, RESAMPLES)

    chances = {side: _chances(matches, found) for side, found in sides.items()}
    return _Line(
        favourite_won=mean([accuracy(p, y) for p, y in zip(locked, won, strict=True)]),
        favourite_chance={
            side: mean([_of_favourite(p, q) for p, q in zip(locked, found, strict=True)])
            for side, found in chances.items()
        },
        brier={
            side: mean([brier(q, y) for q, y in zip(found, won, strict=True)])
            for side, found in chances.items()
        },
    )


def _of_favourite(locked: float, chance: float) -> float:
    """The chance that a side gives the favourite of the locked release. An even call has none."""
    if locked == 0.5:
        return 0.5
    return chance if locked > 0.5 else 1 - chance


def _bin_line(one: SegmentBin, sides: _Sides) -> _BinLine:
    won = [float(team_a_won(match)) for match in one.matches]
    return _BinLine(
        predicted={side: _mean(_chances(one.matches, found)) for side, found in sides.items()},
        observed=_mean(won),
        interval=by_date(one.matches, won, RESAMPLES),
    )


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


# The text.


def _introduction(
    data: CycleData, release: str, found: Segments, shown: Sequence[_Shown]
) -> Iterator[str]:
    if (other := data.runs_instead) is not None:
        yield paragraph(
            "This run scored another release than the one in the lock: engine "
            f"{other.engine_version} with the settings {code(other.parameter_set)}. The locked "
            "release in these tables is that release."
        )
    matches = sum(len(one.matches) for one in found.segments if one.kind == "match_type")
    if found.both:
        yield paragraph(
            f"These tables show how well {release} and the candidate did in each part of play, "
            f"on the {count(matches, 'scored match', 'scored matches')} that both predicted. They "
            "are for information and decide nothing."
        )
    else:
        yield paragraph(
            f"These tables show how well {release} did in each part of play, on all "
            f"{count(matches, 'scored match', 'scored matches')}. They are for information and "
            "decide nothing. The candidate gets counts only in this report, so it is not in them."
        )
    chances = "the chance that each side gave that team" if found.both else "the chance it gave"
    yield paragraph(
        f"The favourite is the team to which {release} gave the better chance. The first table of "
        f"each part shows how often the favourite won, next to {chances}. When the two are "
        "close, the chances were right on average. A match with even chances counts as half a win. "
        "The second table has the Brier score, where lower is better. Both give the two-way "
        f"interval, and `segments.csv` has the date intervals too. {NO_DATE_INTERVAL}"
    )
    both = " For both sides a match is in the bin of that release's chance." if found.both else ""
    yield paragraph(
        f"The third table puts the matches into bins by the chance that {release} gave team A, "
        f"the team that is listed first.{both} Its intervals resample the match dates, and they "
        "are too narrow, because players recur across dates."
    )
    if reasons := [*_reasons(shown)]:
        yield paragraph("Where a table has a count and no result, it says why:")
        yield bullets(reasons)


def _reasons(shown: Sequence[_Shown]) -> Iterator[str]:
    """What the words in the cells mean, for those that are there."""
    used = {one.segment.hidden for one in shown}
    used |= {each.hidden for one in shown for each in one.segment.bins}
    if FEW in used:
        yield (
            f"Too few: there are fewer than {MIN_MATCHES} matches, and the score of so few can "
            "point to one of them."
        )
    if SMALL_POOL in used:
        yield (
            f"Count only: the clubs in this row have fewer than {CLUB_MATCHES} matches together, "
            f"or fewer than {CLUB_PLAYERS} different players. The row for matches without a club "
            "has the same limits."
        )
    if WITHHELD in used:
        yield (
            "Withheld: together with other numbers of this report, the result would give those of "
            f"fewer than {MIN_MATCHES} matches."
        )


def _kind(
    data: CycleData, release: str, kind: Kind, shown: Sequence[_Shown], sides: _Sides
) -> Iterator[str]:
    title, first = _HEADINGS[kind]
    yield heading(3, title)
    if kind == "club":
        yield paragraph(
            f"A club has a row of its own when it has at least {CLUB_MATCHES} scored matches with "
            f"at least {CLUB_PLAYERS} different players. The clubs are numbered by their scored "
            "matches, the most first, and which club has which number is private.",
            *_fewer_compared(data, sides),
        )
    if kind == "rating_band":
        yield paragraph(
            "The mean rating of the four players just before the match, as "
            f"{release} rated them. A new player counts with the rating that everyone starts with."
        )
    names = [_SIDES[side] for side in sides]
    yield table(
        (first, "Matches", "Favourite won", *(f"Chance, {_lower(name)}" for name in names)),
        [
            _row(
                one,
                None
                if one.line is None
                else (
                    two_way(one.line.favourite_won),
                    *(number(found.value) for found in one.line.favourite_chance.values()),
                ),
                1 + len(sides),
            )
            for one in shown
        ],
    )
    yield table(
        (first, "Matches", *(f"Brier score, {_lower(name)}" for name in names)),
        [
            _row(
                one,
                None if one.line is None else tuple(map(two_way, one.line.brier.values())),
                len(sides),
            )
            for one in shown
        ],
    )
    yield table(
        (
            *(first, "Bin", "Matches"),
            *(f"Mean chance, {_lower(name)}" for name in names),
            *("Share won", "Date interval"),
        ),
        [*_bin_rows(shown, len(sides))],
    )


def _fewer_compared(data: CycleData, sides: _Sides) -> Iterator[str]:
    if _CANDIDATE in sides and any(one.match_id not in sides[_CANDIDATE] for one in data.scored):
        yield (
            "The counts here leave out what the candidate did not predict, so they need not fall "
            "from one club to the next."
        )


def _lower(name: str) -> str:
    return name[0].lower() + name[1:]


def _name(segment: Segment) -> str:
    if segment.kind == "match_type":
        return MATCH_TYPES[segment.name]
    return segment.name[0].upper() + segment.name[1:]


def _row(one: _Shown, cells: tuple[str, ...] | None, width: int) -> tuple[str, ...]:
    """The row of a segment, or its count and the reason in each cell."""
    segment = one.segment
    if cells is None:
        cells = (_SAYS[segment.hidden] if segment.hidden else NO_MATCHES,) * width
    return (_name(segment), str(len(segment.matches)), *cells)


def _bin_rows(shown: Sequence[_Shown], sides: int) -> Iterator[tuple[str, ...]]:
    for one in shown:
        for each, line in zip(one.segment.bins, one.bins, strict=True):
            lower, upper = _edges(each)
            if line is None:
                cells = (_SAYS[each.hidden],) * (sides + 2)
            else:
                cells = (
                    *map(number, line.predicted.values()),
                    number(line.observed),
                    interval(line.interval),
                )
            yield (_name(one.segment), f"{lower} to {upper}", str(len(each.matches)), *cells)


def _edges(one: SegmentBin) -> tuple[float, float]:
    return one.index / 10, (one.index + 1) / 10


# The table of numbers.


def _file(shown: Sequence[_Shown], sides: _Sides) -> str:
    """Every number of the part with every digit, and the count of what is left out."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(SEGMENTS_COLUMNS)
    for one in shown:
        for cells in (*_line_cells(one, sides), *_bin_cells(one, sides)):
            # repr of a float reads back as the same number.
            row = [repr(cell) if isinstance(cell, float) else cell for cell in cells]
            writer.writerow((one.segment.kind, one.segment.name, *row))
    return out.getvalue()


def _line_cells(one: _Shown, sides: _Sides) -> Iterator[_Cells]:
    matches, hidden = len(one.segment.matches), one.segment.hidden
    names = [
        (None, "favourite_won"),
        *((side, measure) for measure in ("favourite_chance", "brier") for side in sides),
    ]
    if one.line is None:
        for side, measure in names:
            yield (None, None, side, measure, matches, *[None] * 5, hidden)
        return
    found = [
        one.line.favourite_won,
        *one.line.favourite_chance.values(),
        *one.line.brier.values(),
    ]
    for (side, measure), each in zip(names, found, strict=True):
        ends = (*_ends(each.two_way), *_ends(each.by_date))
        yield (None, None, side, measure, matches, each.value, *ends, None)


def _bin_cells(one: _Shown, sides: _Sides) -> Iterator[_Cells]:
    for each, line in zip(one.segment.bins, one.bins, strict=True):
        start = (*_edges(each),)
        matches = len(each.matches)
        dates = (None, None) if line is None else _ends(line.interval)
        observed = None if line is None else line.observed
        yield (*start, None, "observed", matches, observed, None, None, *dates, each.hidden)
        for side in sides:
            predicted = None if line is None else line.predicted[side]
            yield (*start, side, "predicted", matches, predicted, *[None] * 4, each.hidden)


def _ends(found: Interval | None) -> tuple[float | None, float | None]:
    return (None, None) if found is None else (found.low, found.high)
