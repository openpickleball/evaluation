# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says of the earlier windows when a cycle before it ended without a report."""

import shutil
from datetime import timedelta

import pytest

from conftest import git, match_id
from cycle_ends import ended
from lock_repo import FakeClock, at
from open_evaluation.score_export import known_codes, read_earlier
from open_evaluation.window import Stop
from score_repo import (
    AFTER,
    BRANCH,
    HISTORY,
    LATE,
    LATER,
    THIRD_LOCK,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
)
from test_ended_cycles_scored import REASON
from test_older_windows import (
    FOURTH_LOCK,
    THIRD_EXPORT,
    THIRD_STOP,
    THIRD_WINDOW,
    report,
    row,
)

# The export of cycle 2 has one match less of window 1 than that of cycle 1, and two more. That
# of cycle 3 lacks one more, and one of window 2.
OF_FIRST = [row(92, THIRD_LOCK.replace(day=7)), row(93, THIRD_LOCK.replace(day=8))]
LAST = [*HISTORY, LATE, *WINDOW[2:], *OF_FIRST, *AFTER[1:], *THIRD_WINDOW]
ONLY_FIRST = after_the_stop(399)
SINCE_ITS_OWN = "The window of cycle 01 since its export: 2 of its matches no longer count and 2"
SINCE_SECOND = "The window of cycle 01 since the export of cycle 02: 1 of its matches no longer"
SECOND = "The window of cycle 02 since its export: 1 of its matches no longer count and 0"


def end_the_second(place: ScorePlace, *, killed: bool) -> None:
    """Score cycle 1, and end cycle 2 without a report, after a run that was killed or none."""
    place.write_export((*HISTORY, LATE, *WINDOW, *AFTER, ONLY_FIRST))
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    if killed:

        def kill(*args: object, **given: object) -> None:
            raise KeyboardInterrupt

        with pytest.MonkeyPatch.context() as patch, pytest.raises(KeyboardInterrupt):
            patch.setattr("open_evaluation.score.build_cycle_data", kill)
            place.score(2, clock=FakeClock(LATER))
    place.merge(ended(2, REASON), pull=False)


def lock_the_fourth(place: ScorePlace) -> None:
    """End cycle 3, and give the export that it is scored on."""
    place.to_main()
    place.write_data(*LAST)
    place.write_run(FOURTH_LOCK, Stop(THIRD_STOP, True, FOURTH_LOCK, "c" * 12), cycle=3)
    place.lock(4, FakeClock(at(FOURTH_LOCK)))
    window = (THIRD_LOCK + timedelta(days=1), THIRD_STOP)
    place.write_export(LAST, window=window, exported_at=THIRD_EXPORT)
    place.to_tag(3)


def delete_the_export(place: ScorePlace, cycle: int) -> None:
    version = place.runs(cycle)[1].data_version
    shutil.rmtree(place.store.export_folder(version))


def test_each_window_is_compared_since_the_last_report_that_covered_it(
    scoring: ScorePlace,
) -> None:
    end_the_second(scoring, killed=True)
    lock_the_fourth(scoring)
    text = report(scoring)
    assert SINCE_ITS_OWN in text and SECOND in text
    assert "was not compared" not in text and "were not compared" not in text


def test_a_cycle_that_never_ran_leaves_the_older_window_compared(scoring: ScorePlace) -> None:
    end_the_second(scoring, killed=False)
    lock_the_fourth(scoring)
    text = report(scoring)
    assert SINCE_ITS_OWN in text
    assert (
        "The window of the previous cycle was not compared, because no export that a run of it "
        "read is there." in text
    )
    assert "older ones" not in text


def test_a_deviation_report_on_main_covers_the_windows_up_to_its_cycle(
    scoring: ScorePlace,
) -> None:
    end_the_second(scoring, killed=True)
    scoring.merge({"cycles/02/deviation-1/report.md": "Evidence.\n"}, pull=False)
    lock_the_fourth(scoring)
    text = report(scoring)
    assert SINCE_SECOND in text and SECOND in text


def test_the_next_export_stands_for_one_that_is_gone(scoring: ScorePlace) -> None:
    end_the_second(scoring, killed=True)
    lock_the_fourth(scoring)
    delete_the_export(scoring, 1)
    text = report(scoring)
    assert SINCE_SECOND in text and SECOND in text
    assert (
        "The changes to the window of cycle 01 between the export of cycle 01 and that of cycle "
        "02 were not compared, because the first is not there or cannot be read." in text
    )


def test_no_window_is_compared_without_any_export(scoring: ScorePlace) -> None:
    end_the_second(scoring, killed=True)
    lock_the_fourth(scoring)
    delete_the_export(scoring, 1)
    delete_the_export(scoring, 2)
    text = report(scoring)
    assert "The window of the previous cycle was not compared, and neither were the older ones" in (
        text
    )
    assert (
        "The changes to the window" not in text
        and "since its export" not in text
        and "since the export of" not in text
    )


def test_the_codes_of_every_compared_export_are_known(scoring: ScorePlace) -> None:
    end_the_second(scoring, killed=True)
    lock_the_fourth(scoring)
    code = ONLY_FIRST["match_id"]
    assert code in known_codes(scoring.store, 3)
    result = scoring.public_record()
    assert code in read_earlier(scoring.store, 3, result, since=1).codes
    # With a report of cycle 2, nothing is compared with the export of cycle 1.
    assert code not in read_earlier(scoring.store, 3, None).codes
    assert match_id(92) in read_earlier(scoring.store, 3, None).codes
