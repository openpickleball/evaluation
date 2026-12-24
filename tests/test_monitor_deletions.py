# SPDX-License-Identifier: AGPL-3.0-or-later
"""monitor when the export of a count was deleted on record, or when no export is there at all."""

import hashlib
import shutil
from datetime import date

import pytest

from lock_repo import at
from monitor_data import CALM, EVEN_HISTORY, MONDAYS, Folder, spread, window_rows
from open_evaluation.count import CountRun
from open_evaluation.monitor_record import read_monitoring
from open_evaluation.records import Deletion, RecordsError
from test_monitor import START, folder

__all__ = ["folder"]  # a fixture


@pytest.fixture
def counted(folder: Folder) -> CountRun:
    """A lock and one count, whose export is the only one that is kept."""
    folder.lock()
    rows = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 30), CALM)]
    return folder.count(MONDAYS[0], rows)


def test_a_recorded_deletion_is_an_export_that_was_not_kept(
    folder: Folder, counted: CountRun
) -> None:
    matches = folder.export_file(counted)
    digest, day = hashlib.sha256(matches.read_bytes()).hexdigest(), date(2028, 9, 11)
    name = matches.relative_to(folder.root).as_posix()
    folder.store.delete_export(
        Deletion(digest[:12], digest, MONDAYS[0], at(day), "eighteen-months", (name,))
    )
    assert folder.store.exports() == {}
    [step] = folder.monitor()
    assert not step.run.export_kept
    assert [one.export_kept for one in read_monitoring(folder.store, 1)] == [False]


def test_an_empty_folder_of_exports_is_refused(folder: Folder, counted: CountRun) -> None:
    exports = folder.root / "exports"
    shutil.rmtree(exports)
    exports.mkdir()
    with pytest.raises(RecordsError, match="Is its disk there"):
        folder.monitor()
    assert read_monitoring(folder.store, 1) == ()
