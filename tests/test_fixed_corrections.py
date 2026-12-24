# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact text of the files of a corrected lock, which the code of another cycle reads.

The locked code of the cycle before, and that of every later cycle, renders lock-r1.md
again from the private record and compares every byte. So once a cycle has locked, the
expected texts in this file can never change, as in test_fixed_forms.py. If a test here
fails, change the code back and not the test.
"""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from open_evaluation.lock_correction import LockCorrection, render_correction
from open_evaluation.typed_json import decode, encode
from test_fixed_forms import (
    IN_REPOSITORY,
    LATE,
    LATE_JSON,
    LATE_MD,
    RELEASE,
    STANDARD,
    STANDARD_JSON,
    STANDARD_MD,
)

# The original named another engine digest and wheel, and no candidate.
ENGINES_BEFORE = replace(
    LATE,
    locked_release=replace(RELEASE, wheel_sha256="e" * 64, installed_files_sha256="f" * 64),
    candidate=None,
)
ENGINES = LockCorrection(
    cycle=12,
    number=1,
    corrects="a" * 40,
    corrected_at=datetime(2027, 3, 4, 17, 5, 9, tzinfo=UTC),
    reason="The digest was of another folder.",
    first_score="not_started",
    lock=LATE,
)
ENGINES_MD = f"""\
# Correction 1 of the lock of cycle 12

This file corrects the record of what the lock fixed before the window opened (`METHOD.md`, section 14). The tag `cycle-12-lock-r1` identifies the correction. The original record stays as it is, at the tag `cycle-12-lock`.

Only the record was wrong. The correction changes nothing that was tested.

## Correction

- It corrects: the tag `cycle-12-lock` at commit `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`
- Time: 2027-03-04 17:05:09 UTC
- Reason: The digest was of another folder.
- It was made before any locked score run of the cycle started.

## Corrected values

| Field | Before | After |
| --- | --- | --- |
| `locked_release.wheel_sha256` | `{"e" * 64}` | `{"1" * 64}` |
| `locked_release.installed_files_sha256` | `{"f" * 64}` | `{"2" * 64}` |
| `candidate.kind` | none | `in_repository` |
| `candidate.version` | none | `0.1.0` |
| `candidate.package_sha256` | none | `{"9" * 64}` |
| `candidate.installed_files_sha256` | none | `{"2" * 64}` |
| `candidate.parameter_set` | none | `v1` |
| `candidate.parameter_fingerprint` | none | `fedcba9876543210` |

The full corrected record follows.

{LATE_MD[LATE_MD.index("## Cycle") :]}"""  # noqa: E501
# The first correction had the wrong commit, rule, reason and hashes.
SCORED_BEFORE = replace(
    STANDARD,
    commit="e" * 40,
    rule="feature",
    standard_plan_reason=None,
    method_sha256="0" * 64,
    plan_sha256="1" * 64,
    cycle_json_sha256="2" * 64,
    release_json_sha256="3" * 64,
    package_sha256="4" * 64,
)
SCORED = LockCorrection(
    cycle=1,
    number=2,
    corrects="b" * 40,
    corrected_at=datetime(2027, 4, 14, 0, 0, 0, tzinfo=UTC),
    reason="1. See [this](https://example.org/x_y) | *mail* <me@example.org> & www.example.org #2",
    first_score="public",
    lock=STANDARD,
)
SCORED_MD = f"""\
# Correction 2 of the lock of cycle 01

This file corrects the record of what the lock fixed before the window opened (`METHOD.md`, section 14). The tag `cycle-01-lock-r2` identifies the correction. The original record stays as it is, at the tag `cycle-01-lock`.

Only the record was wrong. The correction changes nothing that was tested.

## Correction

- It corrects: the tag `cycle-01-lock-r1` at commit `bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`
- Time: 2027-04-14 00:00:00 UTC
- Reason: 1\\. See \\[this\\](https: //example.org/x\\_y) \\| \\*mail\\* \\<me(at)example.org\\> \\& www\\. example.org \\#2
- It was made after the locked result of the cycle was public. It creates no new result, and the published result stands.

## Corrected values

| Field | Before | After |
| --- | --- | --- |
| `rule` | `feature` | `none` |
| `standard_plan_reason` | none | `no_plan_merged` |
| `commit` | `eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee` | `4444444444444444444444444444444444444444` |
| `method_sha256` | `{"0" * 64}` | `{"5" * 64}` |
| `plan_sha256` | `{"1" * 64}` | `{"6" * 64}` |
| `cycle_json_sha256` | `{"2" * 64}` | `{"7" * 64}` |
| `release_json_sha256` | `{"3" * 64}` | `{"8" * 64}` |
| `package_sha256` | `{"4" * 64}` | `{"9" * 64}` |

The full corrected record follows.

{STANDARD_MD[STANDARD_MD.index("## Cycle") :]}"""  # noqa: E501


def nested(text: str) -> str:
    """The JSON of a lock record as it stands one level deeper."""
    return text.rstrip("\n").replace("\n", "\n  ")


ENGINES_JSON = f"""\
{{
  "cycle": 12,
  "number": 1,
  "corrects": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "corrected_at": "2027-03-04T17:05:09+00:00",
  "reason": "The digest was of another folder.",
  "first_score": "not_started",
  "lock": {nested(LATE_JSON)}
}}
"""
SCORED_JSON = f"""\
{{
  "cycle": 1,
  "number": 2,
  "corrects": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "corrected_at": "2027-04-14T00:00:00+00:00",
  "reason": "1. See [this](https://example.org/x_y) | *mail* <me@example.org> & www.example.org #2",
  "first_score": "public",
  "lock": {nested(STANDARD_JSON)}
}}
"""


def test_the_text_of_a_correction_never_changes() -> None:
    assert render_correction(ENGINES, ENGINES_BEFORE) == ENGINES_MD
    assert render_correction(SCORED, SCORED_BEFORE) == SCORED_MD


def test_the_text_after_a_run_without_a_public_result_never_changes() -> None:
    old = "- It was made before any locked score run of the cycle started.\n"
    new = (
        "- It was made after a locked score run of the cycle had started, and before the result of "
        "a locked run was public. It changes nothing that decides a number, and it creates no new "
        "result.\n"
    )
    assert ENGINES_MD.count(old) == 1
    started = replace(ENGINES, first_score="started")
    assert render_correction(started, ENGINES_BEFORE) == ENGINES_MD.replace(old, new)
    assert encode(started) == ENGINES_JSON.replace('"not_started"', '"started"').encode()


def test_the_text_of_a_candidate_that_goes_never_changes() -> None:
    before = replace(LATE, candidate=IN_REPOSITORY)
    text = render_correction(replace(ENGINES, lock=replace(LATE, candidate=None)), before)
    table = text.split("## Corrected values\n\n")[1].split("\n\n")[0]
    assert table == "\n".join(
        (
            "| Field | Before | After |",
            "| --- | --- | --- |",
            "| `candidate.kind` | `in_repository` | none |",
            "| `candidate.version` | `0.1.0` | none |",
            f"| `candidate.package_sha256` | `{'9' * 64}` | none |",
            f"| `candidate.installed_files_sha256` | `{'2' * 64}` | none |",
            "| `candidate.parameter_set` | `v1` | none |",
            "| `candidate.parameter_fingerprint` | `fedcba9876543210` | none |",
        )
    )


@pytest.mark.parametrize(("correction", "text"), [(ENGINES, ENGINES_JSON), (SCORED, SCORED_JSON)])
def test_the_json_of_a_correction_never_changes(correction: LockCorrection, text: str) -> None:
    assert encode(correction) == text.encode()
    assert decode(LockCorrection, text.encode()) == correction
