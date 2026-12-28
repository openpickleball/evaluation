# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact text of the private record behind the running totals by longest break.

The code of every later cycle reads it. So once a cycle has locked, the expected text in this
file can never change. If a test here fails, change the code back and not the test.
"""

from open_evaluation.break_totals import BREAKS_FILE, FORMAT, BreakRecord, Cell, GroupSums
from open_evaluation.breaks import GROUPS
from open_evaluation.typed_json import decode, encode

RECORD = BreakRecord(
    format=1,
    cycle=3,
    engine_version="1.0.0",
    parameter_set="v1",
    groups=(
        GroupSums("0 to 7", 45, True, 6.25, 9.5),
        GroupSums("8 to 14", 12, False, 1.5, 2.75),
    ),
    cells=(Cell("0 to 7", 45, (1, 1)), Cell("8 to 14", 12, (0, 1))),
)
TEXT = """{
  "format": 1,
  "cycle": 3,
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
  ]
}
"""


def test_the_text_of_a_record_is_fixed() -> None:
    assert encode(RECORD).decode() == TEXT
    assert decode(BreakRecord, TEXT.encode()) == RECORD


def test_the_words_and_numbers_that_a_later_cycle_goes_by_are_fixed() -> None:
    assert BREAKS_FILE == "break-totals.json"
    assert FORMAT == 1
    assert GROUPS == (
        "0 to 7",
        "8 to 14",
        "15 to 30",
        "31 to 60",
        "61 to 90",
        "91 to 180",
        "181 to 365",
        "over 365",
    )
