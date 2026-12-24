# SPDX-License-Identifier: AGPL-3.0-or-later
"""A later change to the window of a cycle that has no locked result, only a deviation."""

from dataclasses import replace

import pytest

from lock_repo import FakeClock, at
from notes_repo import deviations_part, items
from open_evaluation.deviations import PreviousWindow
from open_evaluation.export_day import export_time
from open_evaluation.window import Stop
from report_data import result_of
from score_repo import AFTER as SECOND_WINDOW
from score_repo import HISTORY, LATE, LATER, THIRD_LOCK, ScorePlace, add_third_lock
from test_cycle_report import report
from test_older_windows import FOURTH_LOCK, THIRD_STOP, THIRD_WINDOW, row
from test_score_deviation import change_method

STAYS = "That cycle's result stays as it was"
NO_RESULT = "That cycle has no locked result. Any report of a deviation run of it stays as it was"


@pytest.mark.parametrize(("has_result", "words"), [(True, STAYS), (False, NO_RESULT)])
def test_the_words_for_a_window(has_result: bool, words: str) -> None:
    result = result_of()
    windows = {
        "previous_window": PreviousWindow(2, 3, 4, has_result),
        "older_windows": (PreviousWindow(1, 5, 6, has_result),),
    }
    text = report(replace(result, deviations=replace(result.deviations, **windows)))
    middle = "A corrected match is in both numbers."
    assert items(deviations_part(text)) == [
        "The window of cycle 02 since its export: 3 of its matches no longer count and 4 count "
        f"only now. {middle} {words}",
        "The window of cycle 01 since the export of cycle 02: 5 of its matches no longer count "
        f"and 6 count only now. {middle} {words}",
    ]


def test_a_cycle_that_only_has_a_deviation(scoring: ScorePlace) -> None:
    """Cycle 1 has no result, cycle 2 has one, and both windows change afterwards."""
    scoring.fail_locked()
    change_method(scoring)
    scored = scoring.score(deviation="The method had a fault.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    scoring.merge({"cycles/01/deviation-1/report.md": text}, pull=False)
    add_third_lock(scoring)
    second = scoring.score(2, clock=FakeClock(LATER))
    found = deviations_part(scoring.report(second.commit, folder="cycles/02"))
    [item] = [one for one in items(found) if one.startswith("The window of cycle 01")]
    assert item.endswith(NO_RESULT)

    scoring.to_main()
    kept = [*HISTORY, LATE, row(94, THIRD_LOCK.replace(day=9)), *SECOND_WINDOW[1:], *THIRD_WINDOW]
    scoring.write_data(*kept)
    scoring.write_run(FOURTH_LOCK, Stop(THIRD_STOP, True, FOURTH_LOCK, "c" * 12), cycle=3)
    scoring.lock(4, FakeClock(at(FOURTH_LOCK)))
    due = export_time(THIRD_STOP, FOURTH_LOCK)
    window = (THIRD_LOCK.replace(day=30), THIRD_STOP)
    scoring.write_export(kept, window=window, exported_at=due)
    scoring.to_tag(3)
    third = scoring.score(3, clock=FakeClock(due))
    found = items(deviations_part(scoring.report(third.commit, folder="cycles/03")))
    ends = {one.split(" since ")[0]: one for one in found if one.startswith("The window of cycle")}
    assert ends["The window of cycle 01"].endswith(NO_RESULT)
    assert ends["The window of cycle 02"].endswith(STAYS)
