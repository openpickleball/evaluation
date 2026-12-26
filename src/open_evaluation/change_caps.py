# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the moves of a candidate past the engine's change caps come to (METHOD.md section 10).

The caps themselves are not here. The part change_caps finds the moves that go past one, and
only this module compares them with the moves that the plan of the lock approves.
"""

import csv
import io
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .codes import looks_like_code
from .criteria import CapResult
from .cycle_plan import ApprovedMove, is_number, same_value, value_text
from .report_text import bullets, code, escape_outside, paragraph, table

CAPS_FILE = "change-caps.csv"
CAPS_COLUMNS = ("setting", "cap", "from", "to", "within_cap")
# The cap of every move when the release in the lock has none at all.
NO_CAPS = "no caps"


@dataclass(frozen=True)
class CapMove:
    """A move of the candidate, with the text of the cap that it is compared with.

    setting is named as in an approved move. old is the value that the candidate starts from:
    that of the release, or the one at which code in this repository repeats it. new is the
    candidate's. Both have the form of Config.to_dict(), and None also stands for a setting that
    is not there. A mapping that gets or loses a key is a move of the whole mapping, which no
    approved move can cover.
    """

    setting: str
    cap: str
    old: Any
    new: Any


def judge(moves: Sequence[CapMove], approved: Iterable[ApprovedMove]) -> CapResult:
    """The result of the caps for a candidate with these moves past one. There must be one."""
    return "broken" if uncovered(moves, approved) else "approved"


def uncovered(moves: Iterable[CapMove], approved: Iterable[ApprovedMove]) -> tuple[CapMove, ...]:
    """The moves past a cap that no approved move covers."""
    listed = {one.setting: one for one in approved}
    return tuple(move for move in moves if not is_covered(move, listed.get(move.setting)))


def say_uncovered(move: CapMove, approved: Iterable[ApprovedMove]) -> str:
    """What a warning before the lock says of a move that no approved move covers.

    The names and values come from the candidate, and nobody may have checked them yet. So a
    text in the form of a code is not repeated.
    """
    said = (
        f"the candidate moves {move.setting} from {value_text(move.old)} to "
        f"{value_text(move.new)}, which is past the change caps (cap: {move.cap}), and "
    )
    one = {one.setting: one for one in approved}.get(move.setting)
    if one is None:
        said += "no approved move covers it"
    else:
        said += f"the plan approves only {value_text(one.old)} to {value_text(one.new)}"
    if looks_like_code(said):
        return (
            "the candidate moves a setting whose name or value has the form of a code past the "
            "change caps, and no approved move covers it"
        )
    return said


def moves_csv(within: Iterable[CapMove], past: Iterable[CapMove]) -> str:
    """The public table of the moves. It has nothing on approvals, which are in the plan.

    The values are JSON in ASCII, so that each comes back exactly. Its escapes can hide a word or
    a code from a check, so moves_text has the same values as people read them.
    """
    rows = [
        (move.setting, move.cap, json.dumps(move.old), json.dumps(move.new), is_within)
        for moves, is_within in ((within, "yes"), (past, "no"))
        for move in moves
    ]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CAPS_COLUMNS)
    for row in sorted(rows):
        setting, cap, old, new, is_within = row
        is_within = NO_CAPS if cap == NO_CAPS else is_within
        writer.writerow((_printable(setting), _printable(cap), old, new, is_within))
    return out.getvalue()


def moves_text(moves: Iterable[CapMove]) -> str:
    """The cells of that table without any escape, for the checks of its words."""
    rows = sorted(
        (move.setting, move.cap, value_text(move.old), value_text(move.new)) for move in moves
    )
    return "\n".join(" ".join(row) for row in rows)


def _printable(text: str) -> str:
    return "".join(char if char.isprintable() else " " for char in text)


def report_moves(moves: Sequence[CapMove], approved: Sequence[ApprovedMove]) -> list[str]:
    """The moves past a cap in a table, and then the approved moves that are not in it."""
    listed = {one.setting: one for one in approved}
    blocks = []
    if moves:
        header = ("Setting", "Cap", "Move", "Approved exception", "Reason in the plan")
        blocks.append(table(header, [_row(move, listed.get(move.setting)) for move in moves]))
    past = {move.setting for move in moves}
    # A mapping as a whole is there because the candidate gave it a key or took one away.
    inside = [one for one in approved if "[" in one.setting and one.setting.split("[")[0] in past]
    others = [one for one in approved if one.setting not in past and one not in inside]
    if inside:
        blocks += [
            paragraph(
                "The plan in the lock also approves these moves inside a mapping of the table. "
                "The candidate changed which keys that mapping has, and no approved move covers "
                "such a change:"
            ),
            list_moves(inside),
        ]
    if others:
        blocks += [
            paragraph(
                "The plan in the lock also approves these moves past a cap. The candidate did "
                "not need them:"
            ),
            list_moves(others),
        ]
    return blocks


def list_moves(approved: Iterable[ApprovedMove]) -> str:
    return bullets(
        f"{code(one.setting)}: {span(one.old, one.new)}. The reason in the plan: "
        f"{escape_outside(one.reason)}"
        for one in approved
    )


def _row(move: CapMove, one: ApprovedMove | None) -> tuple[str, ...]:
    return (
        code(move.setting),
        escape_outside(move.cap),
        span(move.old, move.new),
        exception_text(move, one),
        "none" if one is None else escape_outside(one.reason),
    )


def exception_text(move: CapMove, one: ApprovedMove | None) -> str:
    """Whether the approved move of the setting covers this one, and what it approves."""
    if one is None:
        return "no"
    if is_covered(move, one):
        says = "yes,"
    elif same_value(move.old, one.old):
        says = "no, the plan approves only"
    else:
        says = "no, the approved move starts at another value:"
    return f"{says} {span(one.old, one.new)}"


def span(old: Any, new: Any) -> str:
    """A move as a report shows it, from the old value to the new one."""
    return f"{shown_value(old)} to {shown_value(new)}"


def shown_value(value: Any) -> str:
    text = value_text(value)
    return text if is_number(value) else escape_outside(text)


def is_covered(move: CapMove, one: ApprovedMove | None) -> bool:
    """Whether the approved move of the setting starts at the same value and goes as far."""
    if one is None or not same_value(one.old, move.old):
        return False
    if all(map(is_number, (one.old, one.new, move.new))):
        return min(one.old, one.new) <= move.new <= max(one.old, one.new)
    return same_value(move.new, one.new)
