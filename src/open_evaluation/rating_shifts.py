# SPDX-License-Identifier: AGPL-3.0-or-later
"""How far a candidate moves the rating of each player: METHOD.md section 10.

Section 13 allows no more than the median and the quartiles, and only for at least 20 players.
What names a player is in the private file only.
"""

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass

from .candidate_sections import (
    DESCRIPTIONS,
    RATING_SHIFTS,
    Section,
    SectionError,
    reads_ratings,
)
from .cycle_data import CycleData
from .predict import RATED_FORMATS
from .published_sets import publishes
from .quartiles import MIN_MEMBERS, Quartiles, quartiles
from .report_numbers import count, number
from .report_text import bullets, code, paragraph, table

SHIFTS_FILE = "rating-shifts.csv"
MOVERS_FILE = "rating-movers.csv"
SHIFTS_COLUMNS = (
    *("format", "measure", "players", "q1", "median", "q3"),
    *("one_side_only", "hidden"),
)
FEW = f"fewer than {MIN_MEMBERS}"
# The most that the private file lists for each format.
MOVERS = 20

_TITLE = "Rating shifts"
_MOVER_COLUMNS = ("format", "player", "locked", "candidate", "change")
_HEADER = ("Format", "Players", "Lower quartile", "Median", "Upper quartile")


@dataclass(frozen=True)
class _Mover:
    """A player whom both sides rate. This is private."""

    player: str
    locked: float
    candidate: float

    @property
    def change(self) -> float:
        return self.candidate - self.locked


@dataclass(frozen=True)
class _Shifts:
    """The changes in one format. change and size are None for fewer than 20 players."""

    form: str
    movers: tuple[_Mover, ...]
    change: Quartiles | None
    size: Quartiles | None
    one_side_only: int


@reads_ratings
def build_rating_shifts(data: CycleData) -> Section:
    """The rating-shift summary. It raises without the ratings, and never shows that as zero."""
    if data.locked_ratings is None or data.candidate_ratings is None:
        raise SectionError(
            f"{DESCRIPTIONS[RATING_SHIFTS]} needs the ratings of the locked release and of the "
            "candidate"
        )
    found = [_shifts(data, form.value) for form in RATED_FORMATS]
    if any(one.change is not None for one in found):
        publishes(data.ledger)
    return Section(
        _TITLE,
        "\n\n".join(_body(data, found)),
        {SHIFTS_FILE: _public_file(found)},
        {MOVERS_FILE: _private_file(found).encode()},
    )


def _shifts(data: CycleData, form: str) -> _Shifts:
    locked, candidate = data.locked_ratings[form], data.candidate_ratings[form]
    movers = tuple(
        _Mover(player, locked[player], candidate[player])
        for player in locked
        if player in candidate
    )
    changes = [one.change for one in movers]
    return _Shifts(
        form=form,
        movers=movers,
        change=quartiles(changes),
        size=quartiles(map(abs, changes)),
        one_side_only=len(locked.keys() ^ candidate.keys()),
    )


def _body(data: CycleData, found: Iterable[_Shifts]) -> list[str]:
    release = "the locked release"
    blocks = []
    if (other := data.runs_instead) is not None:
        release = "the release that ran"
        blocks.append(
            paragraph(
                "This run scored another release than the one in the lock: engine "
                f"{other.engine_version} with the settings {code(other.parameter_set)}. The shifts "
                "here are from the ratings of that release."
            )
        )
    blocks += [
        paragraph(
            "This is how far the ratings of the players move with the candidate. The candidate "
            f"and {release} each rated everyone from the same matches, up to the stopping date and "
            "none after it. The two ratings of each player on that day are then compared. Players "
            "whom only one side rates are not in the numbers."
        ),
        paragraph(
            f"The change is the candidate's rating minus that of {release}, so a player with a "
            "change above zero is rated higher by the candidate. A quarter of the players have a "
            "change at or below the lower quartile, half have one at or below the median, and a "
            "quarter have one at or above the upper quartile:"
        ),
        table(_HEADER, [_row(one, one.change, signed=True) for one in found]),
        paragraph(
            "Changes up and down can cancel out in that table. This one has the size of each "
            "change, whichever way it went:"
        ),
        table(_HEADER, [_row(one, one.size) for one in found]),
    ]
    if apart := [_apart(one) for one in found if one.change is not None]:
        blocks.append(bullets(apart))
    blocks.append(
        paragraph(
            f"No other number is given, and none at all for {FEW} players, because it could point "
            "to one person."
        )
    )
    return blocks


def _row(one: _Shifts, spread: Quartiles | None, *, signed: bool = False) -> tuple[str, ...]:
    name = one.form.capitalize()
    if spread is None:
        return (name, *[FEW] * 4)
    values = (spread.q1, spread.median, spread.q3)
    return (name, str(spread.members), *(number(value, signed=signed) for value in values))


def _apart(one: _Shifts) -> str:
    name = one.form.capitalize()
    if not one.one_side_only:
        return f"{name}: every player with a rating has one on both sides."
    have = "has" if one.one_side_only == 1 else "have"
    return (
        f"{name}: {count(one.one_side_only, 'player')} {have} a rating on one side only, and "
        f"{'is' if one.one_side_only == 1 else 'are'} left out."
    )


def _public_file(found: Iterable[_Shifts]) -> str:
    """What the tables show. More digits could be the exact change of one player."""
    rows = []
    for one in found:
        for measure, spread in (("change", one.change), ("size", one.size)):
            if spread is None:
                rows.append((one.form, measure, *[None] * 5, FEW))
                continue
            values = (number(value) for value in (spread.q1, spread.median, spread.q3))
            rows.append((one.form, measure, spread.members, *values, one.one_side_only, None))
    return _csv(SHIFTS_COLUMNS, rows)


def _private_file(found: Iterable[_Shifts]) -> str:
    """The players whose ratings move most in each format, the largest change first."""
    rows = []
    for one in found:
        largest = sorted(one.movers, key=lambda mover: (-abs(mover.change), mover.player))
        rows += [
            (one.form, mover.player, repr(mover.locked), repr(mover.candidate), repr(mover.change))
            for mover in largest[:MOVERS]
        ]
    return _csv(_MOVER_COLUMNS, rows)


def _csv(header: tuple[str, ...], rows: Iterable[tuple[object, ...]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()
