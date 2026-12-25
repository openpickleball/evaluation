# SPDX-License-Identifier: AGPL-3.0-or-later
"""An export whose files were deleted by hand."""

import pytest

from monitor_data import CALM, EVEN_HISTORY, MONDAYS, Folder, spread, window_rows
from open_evaluation.count import CountRun
from open_evaluation.held_exports import read_held
from relock_repo import correct, release_template, wrong_template
from score_repo import ScorePlace
from test_monitor import START, folder
from test_note import ready, write
from test_reason_rules import wrong

__all__ = ["folder", "ready", "release_template", "wrong", "wrong_template"]  # fixtures


@pytest.fixture
def counted(folder: Folder) -> CountRun:
    """A lock and one count, whose export is the only one that is kept."""
    folder.lock()
    rows = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 30), CALM)]
    return folder.count(MONDAYS[0], rows)


def test_monitor_goes_on_when_the_only_export_was_taken_out(
    folder: Folder, counted: CountRun
) -> None:
    """The folder of the export is still there, so its disk is."""
    folder.export_file(counted).unlink()
    [step] = folder.monitor()
    assert not step.run.export_kept
    assert read_held(folder.store).missing


def everything_taken_out(place: ScorePlace) -> None:
    for path in (place.records / "exports").rglob("*"):
        if path.is_file():
            path.unlink()


def test_a_note_can_be_written_when_the_only_exports_were_taken_out(ready: ScorePlace) -> None:
    everything_taken_out(ready)
    assert write(ready) == 1


def test_a_correction_can_be_made_when_the_only_exports_were_taken_out(wrong: ScorePlace) -> None:
    everything_taken_out(wrong)
    assert correct(wrong).correction.number == 1
