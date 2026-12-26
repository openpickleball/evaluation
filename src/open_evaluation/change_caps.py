# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the moves of a candidate past the engine's change caps come to (METHOD.md section 10).

The caps themselves are not here. The part change_caps finds the moves that go past one, and
only this module compares them with the moves that the plan of the lock approves.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from .criteria import CapResult
from .cycle_plan import ApprovedMove, is_number, same_value, value_text
from .report_text import bullets, code, escape_outside, paragraph, table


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
    listed = {one.setting: one for one in approved}
    covered = all(_is_covered(move, listed.get(move.setting)) for move in moves)
    return "approved" if covered else "broken"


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
    exception, reason = "no", "none"
    if one is not None:
        if _is_covered(move, one):
            exception = "yes,"
        elif same_value(move.old, one.old):
            exception = "no, the plan approves only"
        else:
            exception = "no, the approved move starts at another value:"
        exception, reason = f"{exception} {span(one.old, one.new)}", escape_outside(one.reason)
    return (
        code(move.setting),
        escape_outside(move.cap),
        span(move.old, move.new),
        exception,
        reason,
    )


def span(old: Any, new: Any) -> str:
    """A move as a report shows it, from the old value to the new one."""
    return f"{_shown(old)} to {_shown(new)}"


def _shown(value: Any) -> str:
    text = value_text(value)
    return text if is_number(value) else escape_outside(text)


def _is_covered(move: CapMove, one: ApprovedMove | None) -> bool:
    """Whether the approved move of the setting starts at the same value and goes as far."""
    if one is None or not same_value(one.old, move.old):
        return False
    if all(map(is_number, (one.old, one.new, move.new))):
        return min(one.old, one.new) <= move.new <= max(one.old, one.new)
    return same_value(move.new, one.new)
