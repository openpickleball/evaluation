# SPDX-License-Identifier: AGPL-3.0-or-later
"""A broken folder of corrections of a cycle long ago costs a comparison, and no score."""

import pytest

from open_evaluation.records import RecordsError
from relock_repo import add_fourth_lock, release_template
from score_repo import ScorePlace
from test_correction_chain import older, older_template, read
from test_older_windows import report, third

__all__ = ["older", "older_template", "release_template", "third"]  # fixtures


def break_folder(place: ScorePlace, name: str) -> None:
    folder = place.records / name
    if folder.exists():
        folder.rename(place.records / "moved")
    folder.parent.mkdir(exist_ok=True)
    folder.symlink_to(place.records / "no-disk")


@pytest.mark.parametrize("part", ["locks", "corrections"])
def test_the_score_after_next_goes_on(part: str, older: ScorePlace) -> None:
    add_fourth_lock(older)
    break_folder(older, f"{part}/cycle-01")
    locks = read(older, 3)
    assert (locks.older_windows, locks.windows_left_out) == ((), (1,))
    assert locks.corrections == locks.untagged_corrections == ()
    assert locks.unread_corrections == ("cycle-01-lock-r1",)


def test_the_report_says_that_the_window_was_left_out(third: ScorePlace) -> None:
    break_folder(third, "corrections/cycle-01")
    text = " ".join(report(third).split())
    assert "not compared, because a lock record that gives its days is missing or cannot" in text


def test_the_cycle_before_is_still_needed(older: ScorePlace) -> None:
    add_fourth_lock(older)
    break_folder(older, "corrections/cycle-02")
    with pytest.raises(RecordsError, match="cannot be read"):
        read(older, 3)
