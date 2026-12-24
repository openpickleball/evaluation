# SPDX-License-Identifier: AGPL-3.0-or-later
"""The list of exports also names what monitoring still needs."""

from open_evaluation.records import Records
from test_held_exports import WEEKLY, Out, add_count, out, records

__all__ = ["out", "records"]


def test_the_list_says_that_monitor_needs_the_export_of_a_count(records: Records, out: Out) -> None:
    records.keep_export(WEEKLY)
    add_count(records, WEEKLY)
    code, lines = out()
    assert code == 0
    assert "does not say which export can be deleted" in lines[-1]
    assert "until open-eval monitor has handled that count" in lines[-1]
