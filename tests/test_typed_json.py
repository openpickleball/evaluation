# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

import pytest

from open_evaluation.typed_json import JsonError, decode, encode


@dataclass(frozen=True)
class Square:
    kind: Literal["square"]
    side: float


@dataclass(frozen=True)
class Circle:
    kind: Literal["circle"]
    label: str


@dataclass(frozen=True)
class Drawing:
    number: int
    done: bool
    made_on: date
    made_at: datetime
    shape: Square | Circle | None
    days: tuple[date, ...]
    settings: dict[str, object] | None


DRAWING = Drawing(
    number=3,
    done=True,
    made_on=date(2027, 3, 1),
    made_at=datetime(2027, 3, 1, 9, 30, 15, 250, tzinfo=UTC),
    shape=Circle("circle", "round"),
    days=(date(2027, 3, 8), date(2027, 3, 15)),
    settings={"k": [1, 2.5]},
)


def test_a_record_is_read_back_as_it_was() -> None:
    assert decode(Drawing, encode(DRAWING)) == DRAWING
    assert encode(DRAWING).endswith(b"\n")


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ('"number": 3', '"number": true', "number must be a whole number"),
        ('"number": 3', '"number": 3.0', "number must be a whole number"),
        ('"done": true', '"done": 1', "done must be true or false"),
        ('"made_on": "2027-03-01"', '"made_on": "20270301"', "made_on must be a date"),
        ('"made_on": "2027-03-01"', '"made_on": "2027-02-30"', "made_on must be a date"),
        ("+00:00", "", "made_at must be a date and time with a UTC offset"),
        ('"round"', "5", "shape.label must be text"),
        ('"circle"', '"oval"', "shape.kind must be one of square, circle"),
        ('"kind": "circle"', '"kind": "square"', "shape must have exactly these fields"),
        ('"2027-03-15"', "null", "days.1 must be a date"),
        ('"number": 3', '"number": 3, "number": 4', "a field appears twice"),
        ('"number": 3', '"extra": 3', "must have exactly these fields: number, done"),
        ("2.5", "NaN", "not valid JSON"),
        ("{", "", "not valid JSON"),
    ],
)
def test_anything_else_is_refused(old: str, new: str, reason: str) -> None:
    text = encode(DRAWING).decode()
    assert old in text
    with pytest.raises(JsonError, match=reason.replace(".", r"\.")):
        decode(Drawing, text.replace(old, new, 1).encode())


@pytest.mark.parametrize("data", [b"[]", b"\xff", b"5"])
def test_a_file_must_hold_an_object(data: bytes) -> None:
    with pytest.raises(JsonError):
        decode(Drawing, data)
