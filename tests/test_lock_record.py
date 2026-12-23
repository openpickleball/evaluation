# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import fields, replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from open_evaluation.lock_record import EngineLock, History, LockRecord, render_lock
from open_evaluation.terms import HASH_LIST, check_text, load_hashes
from open_evaluation.typed_json import decode, encode
from open_evaluation.window import Stop

ROOT = Path(__file__).parent.parent
LOCKED = EngineLock(
    kind="release",
    version="1.0.0",
    wheel_sha256="1" * 64,
    package_sha256=None,
    installed_files_sha256="2" * 64,
    parameter_set="v1",
    parameter_fingerprint="f9149f3c38a01efc",
)
FIRST = LockRecord(
    cycle=1,
    rule="none",
    standard_plan_reason="no_plan_merged",
    commit="4" * 40,
    locked_at=datetime(2027, 3, 1, 9, 30, 15, tzinfo=UTC),
    lock_date=date(2027, 3, 1),
    window_start=date(2027, 3, 2),
    twelve_month_date=date(2028, 3, 2),
    method_sha256="5" * 64,
    plan_sha256="6" * 64,
    cycle_json_sha256="7" * 64,
    release_json_sha256="8" * 64,
    package_sha256="9" * 64,
    locked_release=LOCKED,
    candidate=None,
    data_version="a" * 12,
    matches_sha256="a" * 64,
    withheld_sha256="b" * 64,
    history=History(1234, date(2026, 12, 1), date(2027, 2, 27), "c" * 64),
    rows_after_lock_date=3,
    previous=None,
    late_reason=None,
)
CANDIDATE = EngineLock(
    kind="in_repository",
    version="0.1.0",
    wheel_sha256=None,
    package_sha256="9" * 64,
    installed_files_sha256="2" * 64,
    parameter_set="v1",
    parameter_fingerprint="3" * 16,
)
SECOND = replace(
    FIRST,
    cycle=2,
    rule="feature",
    standard_plan_reason=None,
    candidate=CANDIDATE,
    previous=Stop(date(2027, 2, 20), True, date(2027, 3, 1), "a" * 12),
)
LATE = replace(
    SECOND,
    previous=Stop(date(2027, 2, 18), False, date(2027, 2, 22), "d" * 12),
    late_reason="The maintainer was ill",
)


@pytest.mark.parametrize("record", [FIRST, SECOND, LATE])
def test_a_record_is_read_back_and_renders_the_same(record: LockRecord) -> None:
    again = decode(LockRecord, encode(record))
    assert again == record
    assert render_lock(again) == render_lock(record)


def test_the_public_text_holds_every_field_of_section_14() -> None:
    text = render_lock(FIRST)
    for expected in (
        "# Lock of cycle 01",
        "Rule: `none`",
        "no plan for it was merged by its lock",
        "4" * 40,
        "2027-03-01 09:30:15 UTC",
        "Lock date L: 2027-03-01",
        "Window start: 2027-03-02",
        "2028-03-02",
        f"| `METHOD.md` | `{'5' * 64}` |",
        f"| `cycles/01/plan.md` | `{'6' * 64}` |",
        f"| `cycles/01/cycle.json` | `{'7' * 64}` |",
        f"| `release.json` | `{'8' * 64}` |",
        f"| `src/open_evaluation/` | `{'9' * 64}` |",
        "1.0.0",
        "1" * 64,
        "2" * 64,
        "f9149f3c38a01efc",
        f"Data version: `{'a' * 12}`",
        "Matches: 1234",
        "First date: 2026-12-01",
        "Last date: 2027-02-27",
        "c" * 64,
        "Rows dated after L, left out: 3",
    ):
        assert expected in text, expected
    assert "Previous cycle" not in text
    assert "Candidate" not in text


def test_the_previous_stop_is_public_from_cycle_2_on() -> None:
    text = render_lock(SECOND)
    assert "Stopping date: 2027-02-20, when the count reached 400 eligible matches" in text
    assert f"Set by the run of 2027-03-01 on data version `{'a' * 12}`" in text
    assert "deviation" not in text
    assert "Candidate" in text


def test_a_late_lock_shows_its_dates_and_keeps_its_reason_private() -> None:
    text = render_lock(LATE)
    assert "Stopping date: 2027-02-18, 12 months after the window started" in text
    assert "run of 2027-02-22" in text
    assert "reported deviation" in text
    assert "ill" not in text.split()


# The late reason and the full hashes of the private files stay out of the public text.
PRIVATE = {"late_reason", "matches_sha256", "withheld_sha256"}


def test_every_public_field_changes_the_text() -> None:
    changes = {
        "cycle": 3,
        "rule": "parameter-set",
        "standard_plan_reason": "stale_plan",
        "locked_at": datetime(2027, 3, 1, 9, 30, 16, tzinfo=UTC),
        "lock_date": date(2027, 3, 8),
        "window_start": date(2027, 3, 9),
        "twelve_month_date": date(2028, 3, 9),
        "locked_release": replace(LOCKED, installed_files_sha256="0" * 64),
        "candidate": replace(CANDIDATE, package_sha256="0" * 64),
        "history": replace(FIRST.history, matches=1),
        "rows_after_lock_date": 0,
        "previous": replace(SECOND.previous, played_on=date(2027, 2, 19)),
    }
    for field in fields(LockRecord):
        change = changes.get(field.name, "0" * 40)
        changed = render_lock(replace(SECOND, **{field.name: change}))
        assert (changed == render_lock(SECOND)) == (field.name in PRIVATE), field.name


def test_the_public_text_passes_the_wording_check() -> None:
    for record in (FIRST, SECOND, LATE):
        check_text(render_lock(record), "lock.md", load_hashes(ROOT / HASH_LIST))
