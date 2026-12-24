# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact text of the files that the code of another cycle reads.

A cycle is scored by the code of its own lock. That code reads what newer code writes:
the lock.md and the lock.json of the next cycle, and the count records of its own window.
It renders lock.md again from lock.json and compares every byte. A deviation on newer
code reads old run records too. So once a cycle has locked, the expected texts in this
file can never change: a new label or a new field would block that cycle for good. If a
test here fails, change the code back and not the test.
"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from open_evaluation.count import CountRun
from open_evaluation.lock_record import EngineLock, History, LockRecord, render_lock
from open_evaluation.run_record import RunRecord
from open_evaluation.typed_json import decode, encode
from open_evaluation.window import Stop

RELEASE = EngineLock(
    kind="release",
    version="1.0.0",
    wheel_sha256="1" * 64,
    package_sha256=None,
    installed_files_sha256="2" * 64,
    parameter_set="v1",
    parameter_fingerprint="0123456789abcdef",
)
STANDARD = LockRecord(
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
    locked_release=RELEASE,
    candidate=None,
    data_version="a" * 12,
    matches_sha256="b" * 64,
    withheld_sha256="c" * 64,
    history=History(1234, date(2026, 12, 1), date(2027, 2, 27), "d" * 64),
    rows_after_lock_date=3,
    previous=None,
    late_reason=None,
)
IN_REPOSITORY = EngineLock(
    kind="in_repository",
    version="0.1.0",
    wheel_sha256=None,
    package_sha256="9" * 64,
    installed_files_sha256="2" * 64,
    parameter_set="v1",
    parameter_fingerprint="fedcba9876543210",
)
# Its own plan with a candidate, and a lock that came late.
LATE = replace(
    STANDARD,
    cycle=12,
    rule="feature",
    standard_plan_reason=None,
    candidate=IN_REPOSITORY,
    previous=Stop(date(2027, 2, 18), False, date(2027, 2, 22), "e" * 12),
    late_reason="The maintainer was ill",
)
COUNT = CountRun(
    cycle=1,
    run_at=datetime(2027, 3, 15, 8, 0, 5, 250000, tzinfo=UTC),
    data_version="a" * 12,
    matches_sha256="b" * 64,
    withheld_sha256="c" * 64,
    rows_after_run_date=2,
    eligible_in_window=400,
    missed_mondays=(date(2027, 3, 8),),
    stop=Stop(date(2027, 3, 12), True, date(2027, 3, 15), "a" * 12),
)
OPEN_COUNT = replace(COUNT, withheld_sha256=None, missed_mondays=(), stop=None)
RUN = RunRecord(
    kind="deviation",
    started_at=datetime(2027, 4, 13, 13, tzinfo=UTC),
    reason="Why.",
    deviation_number=1,
    commit="4" * 40,
    package_version="0.1.0",
    package_sha256="9" * 64,
    data_version="a" * 12,
    matches_sha256="b" * 64,
    withheld_sha256="c" * 64,
    counts_sha256="d" * 64,
    submitter_check="nothing-found",
    resamples=20000,
)
STANDARD_MD = """\
# Lock of cycle 01

This file records what the lock fixed before the window opened (`METHOD.md`, section 14). The tag `cycle-01-lock` identifies the lock.

## Cycle

- Rule: `none`
- Plan: the standard plan, because no plan for it was merged by its lock. This is a reported deviation.
- Commit that the hashes cover: `4444444444444444444444444444444444444444`
- Lock time: 2027-03-01 09:30:15 UTC
- Lock date L: 2027-03-01
- Window start: 2027-03-02
- 12-month date: 2028-03-02

## Files

| File | sha256 |
| --- | --- |
| `METHOD.md` | `5555555555555555555555555555555555555555555555555555555555555555` |
| `cycles/01/plan.md` | `6666666666666666666666666666666666666666666666666666666666666666` |
| `cycles/01/cycle.json` | `7777777777777777777777777777777777777777777777777777777777777777` |
| `release.json` | `8888888888888888888888888888888888888888888888888888888888888888` |
| `src/open_evaluation/` | `9999999999999999999999999999999999999999999999999999999999999999` |

The hash of the package folder is the sha256 of the sorted lines that `sha256sum` prints for its files, with their paths from the top of the repository.

## Engines

| Locked release | |
| --- | --- |
| Kind | engine release |
| Version | 1.0.0 |
| Wheel sha256 | `1111111111111111111111111111111111111111111111111111111111111111` |
| Installed-files digest | `2222222222222222222222222222222222222222222222222222222222222222` |
| Parameter set | v1 |
| Parameter fingerprint | `0123456789abcdef` |

## History at the lock

- Data version: `aaaaaaaaaaaa`
- Matches: 1234
- First date: 2026-12-01
- Last date: 2027-02-27
- History sha256: `dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd`
- Rows dated after L, left out: 3
"""  # noqa: E501
LATE_MD = """\
# Lock of cycle 12

This file records what the lock fixed before the window opened (`METHOD.md`, section 14). The tag `cycle-12-lock` identifies the lock.

## Cycle

- Rule: `feature`
- Plan: as merged
- Commit that the hashes cover: `4444444444444444444444444444444444444444`
- Lock time: 2027-03-01 09:30:15 UTC
- Lock date L: 2027-03-01
- Window start: 2027-03-02
- 12-month date: 2028-03-02

## Files

| File | sha256 |
| --- | --- |
| `METHOD.md` | `5555555555555555555555555555555555555555555555555555555555555555` |
| `cycles/12/plan.md` | `6666666666666666666666666666666666666666666666666666666666666666` |
| `cycles/12/cycle.json` | `7777777777777777777777777777777777777777777777777777777777777777` |
| `release.json` | `8888888888888888888888888888888888888888888888888888888888888888` |
| `src/open_evaluation/` | `9999999999999999999999999999999999999999999999999999999999999999` |

The hash of the package folder is the sha256 of the sorted lines that `sha256sum` prints for its files, with their paths from the top of the repository.

## Engines

| Locked release | |
| --- | --- |
| Kind | engine release |
| Version | 1.0.0 |
| Wheel sha256 | `1111111111111111111111111111111111111111111111111111111111111111` |
| Installed-files digest | `2222222222222222222222222222222222222222222222222222222222222222` |
| Parameter set | v1 |
| Parameter fingerprint | `0123456789abcdef` |

| Candidate | |
| --- | --- |
| Kind | code in this repository |
| Version | 0.1.0 |
| Package source sha256 | `9999999999999999999999999999999999999999999999999999999999999999` |
| Installed-files digest | `2222222222222222222222222222222222222222222222222222222222222222` |
| Parameter set | v1 |
| Parameter fingerprint | `fedcba9876543210` |

## History at the lock

- Data version: `aaaaaaaaaaaa`
- Matches: 1234
- First date: 2026-12-01
- Last date: 2027-02-27
- History sha256: `dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd`
- Rows dated after L, left out: 3

## Previous cycle

- Stopping date: 2027-02-18, 12 months after the window started
- Set by the run of 2027-02-22 on data version `eeeeeeeeeeee`
- This lock was taken on 2027-03-01, in a later session than that run. This is a reported deviation.
"""  # noqa: E501
STANDARD_JSON = """\
{
  "cycle": 1,
  "rule": "none",
  "standard_plan_reason": "no_plan_merged",
  "commit": "4444444444444444444444444444444444444444",
  "locked_at": "2027-03-01T09:30:15+00:00",
  "lock_date": "2027-03-01",
  "window_start": "2027-03-02",
  "twelve_month_date": "2028-03-02",
  "method_sha256": "5555555555555555555555555555555555555555555555555555555555555555",
  "plan_sha256": "6666666666666666666666666666666666666666666666666666666666666666",
  "cycle_json_sha256": "7777777777777777777777777777777777777777777777777777777777777777",
  "release_json_sha256": "8888888888888888888888888888888888888888888888888888888888888888",
  "package_sha256": "9999999999999999999999999999999999999999999999999999999999999999",
  "locked_release": {
    "kind": "release",
    "version": "1.0.0",
    "wheel_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
    "package_sha256": null,
    "installed_files_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
    "parameter_set": "v1",
    "parameter_fingerprint": "0123456789abcdef"
  },
  "candidate": null,
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "withheld_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "history": {
    "matches": 1234,
    "first": "2026-12-01",
    "last": "2027-02-27",
    "sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
  },
  "rows_after_lock_date": 3,
  "previous": null,
  "late_reason": null
}
"""
LATE_JSON = """\
{
  "cycle": 12,
  "rule": "feature",
  "standard_plan_reason": null,
  "commit": "4444444444444444444444444444444444444444",
  "locked_at": "2027-03-01T09:30:15+00:00",
  "lock_date": "2027-03-01",
  "window_start": "2027-03-02",
  "twelve_month_date": "2028-03-02",
  "method_sha256": "5555555555555555555555555555555555555555555555555555555555555555",
  "plan_sha256": "6666666666666666666666666666666666666666666666666666666666666666",
  "cycle_json_sha256": "7777777777777777777777777777777777777777777777777777777777777777",
  "release_json_sha256": "8888888888888888888888888888888888888888888888888888888888888888",
  "package_sha256": "9999999999999999999999999999999999999999999999999999999999999999",
  "locked_release": {
    "kind": "release",
    "version": "1.0.0",
    "wheel_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
    "package_sha256": null,
    "installed_files_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
    "parameter_set": "v1",
    "parameter_fingerprint": "0123456789abcdef"
  },
  "candidate": {
    "kind": "in_repository",
    "version": "0.1.0",
    "wheel_sha256": null,
    "package_sha256": "9999999999999999999999999999999999999999999999999999999999999999",
    "installed_files_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
    "parameter_set": "v1",
    "parameter_fingerprint": "fedcba9876543210"
  },
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "withheld_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "history": {
    "matches": 1234,
    "first": "2026-12-01",
    "last": "2027-02-27",
    "sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
  },
  "rows_after_lock_date": 3,
  "previous": {
    "played_on": "2027-02-18",
    "reached": false,
    "set_on": "2027-02-22",
    "data_version": "eeeeeeeeeeee"
  },
  "late_reason": "The maintainer was ill"
}
"""
COUNT_JSON = """\
{
  "cycle": 1,
  "run_at": "2027-03-15T08:00:05.250000+00:00",
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "withheld_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "rows_after_run_date": 2,
  "eligible_in_window": 400,
  "missed_mondays": [
    "2027-03-08"
  ],
  "stop": {
    "played_on": "2027-03-12",
    "reached": true,
    "set_on": "2027-03-15",
    "data_version": "aaaaaaaaaaaa"
  }
}
"""
OPEN_COUNT_JSON = """\
{
  "cycle": 1,
  "run_at": "2027-03-15T08:00:05.250000+00:00",
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "withheld_sha256": null,
  "rows_after_run_date": 2,
  "eligible_in_window": 400,
  "missed_mondays": [],
  "stop": null
}
"""
RUN_JSON = """\
{
  "kind": "deviation",
  "started_at": "2027-04-13T13:00:00+00:00",
  "reason": "Why.",
  "deviation_number": 1,
  "commit": "4444444444444444444444444444444444444444",
  "package_version": "0.1.0",
  "package_sha256": "9999999999999999999999999999999999999999999999999999999999999999",
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "withheld_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "counts_sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
  "submitter_check": "nothing-found",
  "resamples": 20000,
  "refusal": null
}
"""


def test_the_text_of_a_lock_never_changes() -> None:
    assert render_lock(STANDARD) == STANDARD_MD
    assert render_lock(LATE) == LATE_MD


@pytest.mark.parametrize(
    ("reason", "text"),
    [
        ("parity_failed", "its in-repository candidate failed its parity test at the lock"),
        (
            "stale_plan",
            "its merged plan's candidate was built on, or its in-repository parity was shown "
            "against, a release other than the one in `release.json` at its lock",
        ),
    ],
)
def test_the_text_of_each_standard_reason_never_changes(reason: str, text: str) -> None:
    assert render_lock(replace(STANDARD, standard_plan_reason=reason)) == swap(
        STANDARD_MD, "no plan for it was merged by its lock", text
    )


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        ("engine", "engine with its own wheel"),
        ("parameters", "the locked release with other parameter values"),
    ],
)
def test_the_text_of_each_candidate_with_a_wheel_never_changes(kind: str, text: str) -> None:
    candidate = replace(
        IN_REPOSITORY, kind=kind, version="1.1.0", wheel_sha256="3" * 64, package_sha256=None
    )
    expected = swap(LATE_MD, "code in this repository", text)
    expected = swap(expected, "| Version | 0.1.0 |", "| Version | 1.1.0 |")
    expected = swap(
        expected, f"| Package source sha256 | `{'9' * 64}` |", f"| Wheel sha256 | `{'3' * 64}` |"
    )
    assert render_lock(replace(LATE, candidate=candidate)) == expected


def test_the_text_of_the_previous_stop_never_changes() -> None:
    previous = Stop(date(2027, 2, 20), True, date(2027, 3, 1), "e" * 12)
    start = LATE_MD.index("- Stopping date:")
    assert render_lock(replace(LATE, previous=previous, late_reason=None)) == LATE_MD[:start] + (
        "- Stopping date: 2027-02-20, when the count reached 400 eligible matches\n"
        "- Set by the run of 2027-03-01 on data version `eeeeeeeeeeee`\n"
    )


@pytest.mark.parametrize(
    ("record", "text"),
    [
        (STANDARD, STANDARD_JSON),
        (LATE, LATE_JSON),
        (COUNT, COUNT_JSON),
        (OPEN_COUNT, OPEN_COUNT_JSON),
        (RUN, RUN_JSON),
    ],
)
def test_the_json_of_a_private_record_never_changes(record: object, text: str) -> None:
    assert encode(record) == text.encode()
    assert decode(type(record), text.encode()) == record


def swap(text: str, old: str, new: str) -> str:
    """The text with its one old part replaced."""
    assert text.count(old) == 1
    return text.replace(old, new)
