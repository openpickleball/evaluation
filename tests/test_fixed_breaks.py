# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact text of the private record behind the running totals by longest break.

The code of every other cycle reads it, also that of an earlier one that is scored late. So once
a cycle has locked, the expected text in this file can never change. If a test here fails, change
the code back and not the test.
"""

import hashlib

from open_evaluation.break_totals import (
    BREAKS_FILE,
    FORMAT,
    LEAST_IN_A_RECORD,
    BreakRecord,
    Cell,
    GroupSums,
    JoinedBatch,
    sealed,
)
from open_evaluation.breaks import GROUPS
from open_evaluation.typed_json import decode, encode

NAMES = (
    "0 to 7",
    "8 to 14",
    "15 to 30",
    "31 to 60",
    "61 to 90",
    "91 to 180",
    "181 to 365",
    "over 365",
)
RECORD = BreakRecord(
    format=1,
    cycle=3,
    run=0,
    engine_version="1.0.0",
    parameter_set="v1",
    groups=(
        GroupSums("0 to 7", 45, True, 6.25, 9.5),
        GroupSums("8 to 14", 12, False, 1.5, 2.75),
        *(GroupSums(name, 0, False, 0.0, 0.0) for name in NAMES[2:]),
    ),
    cells=(Cell("0 to 7", 45, (1, 1)), Cell("8 to 14", 12, (0, 1))),
    batches=(),
    sha256="",
)
BATCHES = (JoinedBatch("8 to 14", (1, 3)), JoinedBatch("over 365", (1, 2, 5)))
TEXT = """{
  "format": 1,
  "cycle": 3,
  "run": 2,
  "engine_version": "1.0.0",
  "parameter_set": "v1",
  "groups": [
    {
      "name": "0 to 7",
      "matches": 45,
      "shown": true,
      "share_mae_sum": 6.25,
      "brier_sum": 9.5
    },
    {
      "name": "8 to 14",
      "matches": 12,
      "shown": false,
      "share_mae_sum": 1.5,
      "brier_sum": 2.75
    },
    {
      "name": "15 to 30",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    },
    {
      "name": "31 to 60",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    },
    {
      "name": "61 to 90",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    },
    {
      "name": "91 to 180",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    },
    {
      "name": "181 to 365",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    },
    {
      "name": "over 365",
      "matches": 0,
      "shown": false,
      "share_mae_sum": 0.0,
      "brier_sum": 0.0
    }
  ],
  "cells": [
    {
      "group": "0 to 7",
      "size": 45,
      "factors": [
        1,
        1
      ]
    },
    {
      "group": "8 to 14",
      "size": 12,
      "factors": [
        0,
        1
      ]
    }
  ],
  "batches": [
    {
      "group": "8 to 14",
      "cycles": [
        1,
        3
      ]
    },
    {
      "group": "over 365",
      "cycles": [
        1,
        2,
        5
      ]
    }
  ],
  "sha256": "be8761e6e2b8f1134882b6ab5c33b64cd74577428e635a4c2c475642e6c94709"
}
"""


def test_the_text_of_a_record_is_fixed() -> None:
    record = sealed(RECORD, 2, BATCHES)
    assert encode(record).decode() == TEXT
    assert decode(BreakRecord, TEXT.encode()) == record


def test_the_sha256_is_that_of_the_file_with_an_empty_one() -> None:
    [line] = [line for line in TEXT.splitlines() if '"sha256"' in line]
    empty = TEXT.replace(line, '  "sha256": ""')
    assert line == f'  "sha256": "{hashlib.sha256(empty.encode()).hexdigest()}"'


def test_the_words_and_numbers_that_other_cycles_go_by_are_fixed() -> None:
    assert BREAKS_FILE == "break-totals.json"
    assert FORMAT == 1
    assert LEAST_IN_A_RECORD == 20
    assert GROUPS == NAMES
