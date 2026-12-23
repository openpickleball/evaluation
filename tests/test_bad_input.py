# SPDX-License-Identifier: AGPL-3.0-or-later
"""Input that is wrong in ways a parser can trip over is refused with a message."""

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, match_id, match_row
from lock_repo import FIRST_LOCK, FakeClock, at
from open_evaluation.count import CountError, run_count
from open_evaluation.cycle_plan import CyclePlanError, parse_cycle_plan
from open_evaluation.dataset import InputError, parse_matches
from open_evaluation.records import Records
from open_evaluation.release import ReleaseFileError, read_release
from open_evaluation.schedule import parse_schedule
from open_evaluation.typed_json import JsonError, decode, encode
from test_lock_record import FIRST

DEEP = b'{"a":' * 100_000 + b"1" + b"}" * 100_000


@dataclass(frozen=True)
class Note:
    text: str
    size: float
    more: dict[str, object] | None


NOTE = Note("some words", 2.5, {"key": ["value"]})


def test_a_number_too_large_for_a_float_is_refused() -> None:
    data = encode(NOTE).replace(b"2.5", b"1" + b"0" * 400)
    with pytest.raises(JsonError, match="size must be a number"):
        decode(Note, data)


def test_json_that_is_nested_too_deeply_is_refused() -> None:
    with pytest.raises(JsonError):
        decode(Note, DEEP)
    with pytest.raises(CyclePlanError):
        parse_cycle_plan(DEEP, 1)


@pytest.mark.parametrize("bad", [rb"\u0000", rb"\ud800", rb"\udfff"])
@pytest.mark.parametrize("word", [b"words", b"key", b"value"])
def test_text_that_cannot_be_passed_on_is_refused(bad: bytes, word: bytes) -> None:
    data = encode(NOTE)
    assert word in data
    with pytest.raises(JsonError, match="text"):
        decode(Note, data.replace(word, word + bad))


def test_a_pair_of_surrogates_is_one_character() -> None:
    data = encode(NOTE).replace(b"words", rb"\ud83c\udfbe")
    assert decode(Note, data).text == "some \U0001f3be"


def test_a_record_that_could_not_be_read_back_is_not_written() -> None:
    # An argument that is not UTF-8 reaches Python with such a character.
    with pytest.raises(JsonError, match="text"):
        encode(replace(FIRST, late_reason="ill\udcff"))


@pytest.mark.parametrize("bad", [rb"\u0000", rb"\ud800"])
def test_a_release_file_with_unusable_text_is_refused(bad: bytes, tmp_path: Path) -> None:
    path = tmp_path / "release.json"
    root = Path(__file__).parent.parent
    path.write_bytes((root / "release.json").read_bytes().replace(b'"v1"', b'"v1' + bad + b'"'))
    with pytest.raises(ReleaseFileError, match=r"release\.json"):
        read_release(path)


def test_a_release_file_that_is_nested_too_deeply_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "release.json"
    path.write_bytes(DEEP)
    with pytest.raises(ReleaseFileError, match=r"release\.json"):
        read_release(path)


@pytest.mark.parametrize(
    "changes",
    [
        {"played_at": "2027-03-20T18:30:00Z"},
        {"played_on": "0001-01-01", "played_at": "0001-01-01T00:00:00+23:59"},
        {"played_on": "9999-12-31", "played_at": "9999-12-31T23:59:00-23:59"},
    ],
)
def test_the_schedule_refuses_a_time_that_the_full_reader_refuses(changes: dict[str, str]) -> None:
    data = csv_bytes(match_row(1), match_row(2, **changes))
    with pytest.raises(InputError) as full:
        parse_matches(data)
    with pytest.raises(InputError) as schedule:
        parse_schedule(data)
    assert schedule.value.match_id == match_id(2)
    assert str(schedule.value) == str(full.value)


@pytest.mark.parametrize("change", [{"parameter_fingerprint": "0" * 16}, {"parameter_set": "v9"}])
def test_a_count_with_other_parameters_than_the_lock_is_refused(
    change: dict[str, str], tmp_path: Path
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "matches.csv").write_bytes(csv_bytes(match_row(1)))
    lock = replace(FIRST, locked_release=replace(FIRST.locked_release, **change))
    records = Records(tmp_path / "records")
    records.write_pending(1, "a" * 40, encode(lock), b"history")
    records.finish(1, "a" * 40)
    with pytest.raises(CountError, match="checkout of the tag cycle-01-lock"):
        run_count(data, records.root, FakeClock(at(FIRST_LOCK + timedelta(weeks=1))))
    assert records.counts(1) == []
