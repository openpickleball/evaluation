# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write a dataclass as JSON, and read it back with every field and type checked.

A lock depends on what these files say, so a file with a missing, extra or
repeated field is refused and never guessed at.
"""

import json
import math
import re
from dataclasses import asdict, fields, is_dataclass
from datetime import date, datetime
from types import UnionType
from typing import Any, Literal, NoReturn, Union, get_args, get_origin, get_type_hints

from . import OpenEvalError

_DATE = re.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}")


class JsonError(OpenEvalError):
    """A JSON file does not hold what it should. The message names the field."""


def encode(record: object) -> bytes:
    """The dataclass as indented JSON, with its fields in order."""
    return (json.dumps(asdict(record), indent=2, default=_date_text) + "\n").encode()


def _date_text(value: object) -> str:
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"{type(value).__name__} cannot be written")


def load(data: bytes) -> dict[str, Any]:
    """The JSON object in these bytes. Raises JsonError for anything else."""
    try:
        found = json.loads(data, object_pairs_hook=_unique, parse_constant=_refuse_constant)
    except ValueError:
        raise JsonError("not valid JSON") from None
    if not isinstance(found, dict):
        raise JsonError("must hold one JSON object")
    return found


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise JsonError("a field appears twice")
    return found


def _refuse_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


def decode[Record](kind: type[Record], data: bytes) -> Record:
    """The dataclass that encode wrote these bytes from."""
    return read(kind, load(data))


def read[Record](kind: type[Record], value: dict[str, Any]) -> Record:
    """The dataclass that a JSON object holds."""
    return _read(kind, value, "")


def _read(kind: Any, value: Any, where: str) -> Any:
    origin = get_origin(kind)
    if origin in (Union, UnionType):
        return _read_union(get_args(kind), value, where)
    if is_dataclass(kind):
        return _read_fields(kind, value, where)
    if origin is Literal:
        if not isinstance(value, str) or value not in get_args(kind):
            _refuse(where, f"one of {', '.join(get_args(kind))}")
        return value
    if origin is tuple:
        if not isinstance(value, list):
            _refuse(where, "a list")
        return tuple(_read(get_args(kind)[0], one, f"{where}.{n}") for n, one in enumerate(value))
    if origin is dict:
        if not isinstance(value, dict):
            _refuse(where, "a JSON object")
        return value
    return _READERS[kind](value, where)


def _read_union(kinds: tuple[Any, ...], value: Any, where: str) -> Any:
    if value is None and type(None) in kinds:
        return None
    choices = [kind for kind in kinds if kind is not type(None)]
    if len(choices) == 1:
        return _read(choices[0], value, where)
    # Each of several dataclasses names itself in its field kind.
    named = {get_args(get_type_hints(choice)["kind"])[0]: choice for choice in choices}
    if not isinstance(value, dict):
        _refuse(where, "a JSON object")
    name = value.get("kind")
    if not isinstance(name, str) or name not in named:
        _refuse(f"{where}.kind", f"one of {', '.join(named)}")
    return _read(named[name], value, where)


def _read_fields(kind: Any, value: Any, where: str) -> Any:
    names = [field.name for field in fields(kind)]
    if not isinstance(value, dict) or value.keys() != set(names):
        raise JsonError(f"{where or 'the file'} must have exactly these fields: {', '.join(names)}")
    hints = get_type_hints(kind)
    prefix = f"{where}." if where else ""
    return kind(**{name: _read(hints[name], value[name], f"{prefix}{name}") for name in names})


def _refuse(where: str, allowed: str) -> NoReturn:
    raise JsonError(f"{where} must be {allowed}")


def _text(value: Any, where: str) -> str:
    return value if isinstance(value, str) else _refuse(where, "text")


def _boolean(value: Any, where: str) -> bool:
    return value if isinstance(value, bool) else _refuse(where, "true or false")


def _whole(value: Any, where: str) -> int:
    # type(), because a bool is also an int.
    return value if type(value) is int else _refuse(where, "a whole number")


def _number(value: Any, where: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        _refuse(where, "a number")
    return value


def _day(value: Any, where: str) -> date:
    try:
        if isinstance(value, str) and _DATE.fullmatch(value):
            return date.fromisoformat(value)
    except ValueError:
        pass
    _refuse(where, "a date written YYYY-MM-DD")


def _moment(value: Any, where: str) -> datetime:
    try:
        moment = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        moment = None
    if moment is None or moment.utcoffset() is None:
        _refuse(where, "a date and time with a UTC offset")
    return moment


_READERS = {
    str: _text,
    bool: _boolean,
    int: _whole,
    float: _number,
    date: _day,
    datetime: _moment,
}
