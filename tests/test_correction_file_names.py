# SPDX-License-Identifier: AGPL-3.0-or-later
"""No section of a report can give a file the name of a public correction."""

from dataclasses import replace

import pytest

from open_evaluation.candidate_sections import Section
from open_evaluation.cycle_report import ReportError, render
from open_evaluation.cycle_result import CycleResult
from report_data import with_candidate
from test_cycle_report import result

__all__ = ["result"]


def files_with(result: CycleResult, name: str) -> dict[str, str]:
    section = Section("Part", "Text.", {name: "a\n1\n"}, {})
    return render(replace(with_candidate(result), sections=(section,)))


@pytest.mark.parametrize("name", ["lock-r1.md", "lock-r12.md", "Lock-R1.md", "LOCK-R2.MD"])
def test_the_name_of_a_correction_is_taken(name: str, result: CycleResult) -> None:
    with pytest.raises(ReportError, match=name):
        files_with(result, name)


@pytest.mark.parametrize("name", ["lock-r1.csv", "lock-rules.md", "block-r1.md"])
def test_other_names_are_free(name: str, result: CycleResult) -> None:
    assert name in files_with(result, name)
