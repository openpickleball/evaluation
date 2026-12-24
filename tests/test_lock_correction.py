# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a correction of a lock record can change, and how strictly it is read."""

import json
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from open_evaluation import OpenEvalError
from open_evaluation.lock_correction import (
    CHANGEABLE,
    CorrectionError,
    LockCorrection,
    changed_fields,
    lock_in_force,
    read_corrections,
    render_correction,
)
from open_evaluation.lock_record import History, LockRecord, render_lock
from open_evaluation.records import Records
from open_evaluation.typed_json import JsonError, encode
from open_evaluation.window import Stop
from test_lock_record import CANDIDATE, FIRST, LATE, SECOND

COMMIT = "a" * 40
# A new field of LockRecord must be put into one of these two by hand. A correction can
# change only a value that has to match the files and engines of the lock.
CAN_CHANGE = {
    "commit": "e" * 40,
    "rule": "feature",
    "standard_plan_reason": "stale_plan",
    "method_sha256": "e" * 64,
    "plan_sha256": "e" * 64,
    "cycle_json_sha256": "e" * 64,
    "release_json_sha256": "e" * 64,
    "package_sha256": "e" * 64,
    "locked_release": replace(FIRST.locked_release, installed_files_sha256="e" * 64),
    "candidate": CANDIDATE,
}
IS_FIXED = {
    "cycle": 3,
    "locked_at": FIRST.locked_at + timedelta(seconds=1),
    "lock_date": date(2027, 3, 8),
    "window_start": date(2027, 3, 3),
    "twelve_month_date": date(2028, 3, 3),
    "data_version": "e" * 12,
    "matches_sha256": "e" * 64,
    "withheld_sha256": "e" * 64,
    "history": History(1235, date(2026, 12, 1), date(2027, 2, 27), "c" * 64),
    "rows_after_lock_date": 4,
    "previous": Stop(date(2027, 2, 20), True, date(2027, 3, 1), "e" * 12),
    "late_reason": "Another reason",
}
ONE = LockCorrection(
    cycle=1,
    number=1,
    corrects="b" * 40,
    corrected_at=datetime(2027, 3, 4, 17, 5, 9, tzinfo=UTC),
    reason="The digest was of another folder.",
    first_score="not_started",
    lock=replace(FIRST, method_sha256="e" * 64),
)
TWO = replace(ONE, number=2, corrects="c" * 40, lock=replace(ONE.lock, plan_sha256="f" * 64))


def keep(store: Records, number: int, correction: LockCorrection) -> None:
    store.write_pending_correction(1, number, COMMIT, encode(correction))
    store.finish_correction(1, number, COMMIT)


@pytest.fixture
def store(tmp_path: Path, no_flush: None) -> Records:
    """A records folder in which cycle 1 is locked."""
    records = Records(tmp_path / "records")
    records.write_pending(1, COMMIT, encode(FIRST), b"history")
    records.finish(1, COMMIT)
    return records


def test_every_field_of_a_lock_record_can_change_or_is_fixed() -> None:
    names = {field.name for field in fields(LockRecord)}
    assert CAN_CHANGE.keys() | IS_FIXED.keys() == names
    assert CAN_CHANGE.keys().isdisjoint(IS_FIXED)
    assert CHANGEABLE == CAN_CHANGE.keys()


@pytest.mark.parametrize("name", CAN_CHANGE)
def test_a_correction_can_change_what_has_to_match_the_files_and_engines(
    name: str, store: Records
) -> None:
    correction = replace(ONE, lock=replace(FIRST, **{name: CAN_CHANGE[name]}))
    keep(store, 1, correction)
    assert read_corrections(store, 1) == (correction,)
    assert lock_in_force(store, 1) == correction.lock


@pytest.mark.parametrize("name", IS_FIXED)
def test_a_correction_that_changes_anything_else_is_refused(name: str, store: Records) -> None:
    keep(store, 1, replace(ONE, lock=replace(ONE.lock, **{name: IS_FIXED[name]})))
    with pytest.raises(CorrectionError, match=name):
        read_corrections(store, 1)
    with pytest.raises(CorrectionError, match=name):
        lock_in_force(store, 1)


def test_the_same_moment_in_another_time_zone_is_another_text(store: Records) -> None:
    moved = FIRST.locked_at.astimezone(timezone(timedelta(hours=1)))
    keep(store, 1, replace(ONE, lock=replace(ONE.lock, locked_at=moved)))
    with pytest.raises(CorrectionError, match="locked_at"):
        read_corrections(store, 1)


# The record in force.


def test_without_a_correction_the_original_is_in_force(store: Records) -> None:
    assert read_corrections(store, 1) == ()
    assert lock_in_force(store, 1) == FIRST


def test_an_unfinished_correction_is_not_in_force(store: Records) -> None:
    store.write_pending_correction(1, 1, COMMIT, encode(ONE))
    assert lock_in_force(store, 1) == FIRST


def test_the_last_correction_is_in_force(store: Records) -> None:
    keep(store, 1, ONE)
    keep(store, 2, TWO)
    assert read_corrections(store, 1) == (ONE, TWO)
    assert lock_in_force(store, 1) == TWO.lock


# What is refused.


def test_a_gap_in_the_numbers_is_refused(store: Records) -> None:
    keep(store, 2, TWO)
    with pytest.raises(CorrectionError, match="numbers"):
        read_corrections(store, 1)


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"cycle": 2}, "cycle"),
        ({"number": 2}, "number"),
        ({"lock": FIRST}, "changes nothing"),
        ({"corrects": "b" * 39}, "corrects"),
        ({"corrects": "B" * 40}, "corrects"),
        ({"corrected_at": ONE.corrected_at.replace(microsecond=1)}, "corrected_at"),
        (
            {"corrected_at": ONE.corrected_at.astimezone(timezone(timedelta(hours=1)))},
            "corrected_at",
        ),
        ({"reason": ""}, "reason"),
        ({"reason": "  "}, "reason"),
        ({"reason": "Two\nlines."}, "reason"),
        ({"reason": "Tab\there."}, "reason"),
        ({"reason": "A caf\u00e9."}, "reason"),
        # Either would break the table of the public file.
        ({"lock": replace(FIRST, commit="a|b")}, "commit"),
        ({"lock": replace(FIRST, commit="a`b")}, "commit"),
        ({"lock": replace(FIRST, commit="")}, "commit"),
    ],
)
def test_an_odd_correction_is_refused(changes: dict[str, object], why: str, store: Records) -> None:
    keep(store, 1, replace(ONE, **changes))
    with pytest.raises(CorrectionError, match=why):
        read_corrections(store, 1)


def test_a_correction_must_change_something_of_the_one_before_it(store: Records) -> None:
    keep(store, 1, ONE)
    keep(store, 2, replace(TWO, lock=ONE.lock))
    with pytest.raises(CorrectionError, match="r2.*changes nothing"):
        read_corrections(store, 1)


def test_a_second_correction_can_go_back_to_the_original(store: Records) -> None:
    keep(store, 1, ONE)
    keep(store, 2, replace(TWO, lock=FIRST))
    assert lock_in_force(store, 1) == FIRST


@pytest.mark.parametrize(
    "edit",
    [
        lambda found: found | {"note": "x"},
        lambda found: {name: value for name, value in found.items() if name != "reason"},
        lambda found: found | {"first_score": "later"},
        lambda found: found | {"first_score": True},
        lambda found: found | {"first_score": None},
        lambda found: found | {"lock": found["lock"] | {"more": 1}},
    ],
)
def test_unknown_missing_and_mistyped_fields_are_refused(
    edit: Callable[[dict[str, object]], dict[str, object]], store: Records
) -> None:
    data = json.dumps(edit(json.loads(encode(ONE)))).encode()
    store.write_pending_correction(1, 1, COMMIT, data)
    store.finish_correction(1, 1, COMMIT)
    with pytest.raises(JsonError):
        read_corrections(store, 1)


def test_a_missing_original_is_refused(store: Records) -> None:
    with pytest.raises(OpenEvalError, match="no lock record of cycle 2"):
        lock_in_force(store, 2)


# What changed, and the public text.


def test_a_changed_engine_is_named_field_by_field() -> None:
    engine = replace(FIRST.locked_release, version="1.0.1", wheel_sha256="e" * 64)
    after = replace(FIRST, commit="e" * 40, locked_release=engine)
    assert changed_fields(FIRST, after) == (
        "commit",
        "locked_release.version",
        "locked_release.wheel_sha256",
    )
    assert changed_fields(FIRST, FIRST) == ()


def test_a_candidate_that_appears_or_goes_is_named_by_each_field_that_it_has() -> None:
    names = (
        "candidate.kind",
        "candidate.version",
        "candidate.package_sha256",
        "candidate.installed_files_sha256",
        "candidate.parameter_set",
        "candidate.parameter_fingerprint",
    )
    after = replace(FIRST, candidate=CANDIDATE)
    assert changed_fields(FIRST, after) == changed_fields(after, FIRST) == names
    text = render_correction(replace(ONE, lock=after), FIRST)
    assert "| `candidate.kind` | none | `in_repository` |" in text
    text = render_correction(replace(ONE, lock=FIRST), after)
    assert "| `candidate.kind` | `in_repository` | none |" in text


def test_the_public_text_ends_with_the_corrected_record_as_a_lock_shows_it() -> None:
    corrected = replace(SECOND, package_sha256="e" * 64)
    text = render_correction(replace(ONE, cycle=2, lock=corrected), SECOND)
    shown = render_lock(corrected)
    assert text.endswith(shown[shown.index("## Cycle\n") :])


def test_the_public_text_has_none_of_the_private_fields() -> None:
    before = replace(LATE, matches_sha256="0a" * 32, withheld_sha256="0b" * 32)
    correction = replace(ONE, cycle=2, lock=replace(before, plan_sha256="e" * 64))
    text = render_correction(correction, before)
    for private in (before.matches_sha256, before.withheld_sha256, before.late_reason):
        assert private not in text
    for name in ("matches_sha256", "withheld_sha256", "late_reason"):
        assert name not in text
